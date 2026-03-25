import os
import sqlite3
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, g, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, 'medical_waste.db')

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-change-me')

WASTE_TYPES = ['infectious', 'plastic', 'sharp', 'chemical']
STATUS_FLOW = ['Requested', 'Picked', 'In Transit', 'Disposed', 'Rejected']
DISPOSAL_METHODS = ['Incinerated', 'Recycled', 'Safely disposed']


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    if os.path.exists(DB_PATH):
        return
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            hospital_name TEXT
        );

        CREATE TABLE waste (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hospital_id INTEGER NOT NULL,
            waste_type TEXT NOT NULL,
            quantity REAL NOT NULL,
            request_time TEXT NOT NULL,
            status TEXT NOT NULL,
            collector_id INTEGER,
            picked_time TEXT,
            in_transit_time TEXT,
            disposed_time TEXT,
            disposal_method TEXT,
            FOREIGN KEY (hospital_id) REFERENCES users(id),
            FOREIGN KEY (collector_id) REFERENCES users(id)
        );
        """
    )
    db.commit()
    db.close()


def current_user():
    user_id = session.get('user_id')
    if not user_id:
        return None
    db = get_db()
    return db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()


@app.context_processor
def inject_user():
    return {'current_user': current_user()}


def require_role(role):
    user = current_user()
    if not user or user['role'] != role:
        return False
    return True


@app.before_request
def ensure_db():
    init_db()


@app.route('/')
def index():
    user = current_user()
    if user:
        return redirect(url_for('dashboard'))
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        role = request.form.get('role', '')
        hospital_name = request.form.get('hospital_name', '').strip() or None

        if not name or not email or not password or role not in ['hospital', 'collector', 'disposal', 'admin']:
            flash('Please fill all required fields.')
            return redirect(url_for('register'))

        if role == 'hospital' and not hospital_name:
            flash('Hospital name is required for hospital accounts.')
            return redirect(url_for('register'))

        db = get_db()
        try:
            db.execute(
                'INSERT INTO users (name, email, password_hash, role, hospital_name) VALUES (?, ?, ?, ?, ?)',
                (name, email, generate_password_hash(password), role, hospital_name)
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash('Email already registered.')
            return redirect(url_for('register'))

        flash('Registration successful. Please log in.')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            return redirect(url_for('dashboard'))
        flash('Invalid credentials.')
        return redirect(url_for('login'))
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))


@app.route('/dashboard')
def dashboard():
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    role = user['role']
    if role == 'hospital':
        return redirect(url_for('hospital_dashboard'))
    if role == 'collector':
        return redirect(url_for('collector_dashboard'))
    if role == 'disposal':
        return redirect(url_for('disposal_dashboard'))
    if role == 'admin':
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('logout'))


@app.route('/hospital', methods=['GET', 'POST'])
def hospital_dashboard():
    if not require_role('hospital'):
        return redirect(url_for('login'))

    user = current_user()
    db = get_db()

    if request.method == 'POST':
        waste_type = request.form.get('waste_type')
        quantity = request.form.get('quantity')
        if waste_type not in WASTE_TYPES:
            flash('Invalid waste type.')
            return redirect(url_for('hospital_dashboard'))
        try:
            quantity_val = float(quantity)
            if quantity_val <= 0:
                raise ValueError
        except (TypeError, ValueError):
            flash('Quantity must be a positive number.')
            return redirect(url_for('hospital_dashboard'))

        db.execute(
            'INSERT INTO waste (hospital_id, waste_type, quantity, request_time, status) VALUES (?, ?, ?, ?, ?)',
            (user['id'], waste_type, quantity_val, datetime.utcnow().isoformat(), 'Requested')
        )
        db.commit()
        flash('Pickup requested.')
        return redirect(url_for('hospital_dashboard'))

    records = db.execute(
        'SELECT * FROM waste WHERE hospital_id = ? ORDER BY request_time DESC',
        (user['id'],)
    ).fetchall()

    return render_template('hospital.html', user=user, records=records, status_flow=STATUS_FLOW)


@app.route('/collector', methods=['GET'])
def collector_dashboard():
    if not require_role('collector'):
        return redirect(url_for('login'))

    db = get_db()
    pending = db.execute(
        'SELECT waste.*, users.hospital_name FROM waste JOIN users ON waste.hospital_id = users.id '
        'WHERE waste.status IN (?, ?, ?) ORDER BY request_time ASC',
        ('Requested', 'Picked', 'In Transit')
    ).fetchall()
    return render_template('collector.html', records=pending)


@app.route('/collector/accept/<int:waste_id>', methods=['POST'])
def collector_accept(waste_id):
    if not require_role('collector'):
        return redirect(url_for('login'))

    user = current_user()
    db = get_db()
    db.execute(
        'UPDATE waste SET status = ?, collector_id = ?, picked_time = ? WHERE id = ? AND status = ?',
        ('Picked', user['id'], datetime.utcnow().isoformat(), waste_id, 'Requested')
    )
    db.commit()
    return redirect(url_for('collector_dashboard'))


@app.route('/collector/reject/<int:waste_id>', methods=['POST'])
def collector_reject(waste_id):
    if not require_role('collector'):
        return redirect(url_for('login'))

    db = get_db()
    db.execute(
        'UPDATE waste SET status = ? WHERE id = ? AND status = ?',
        ('Rejected', waste_id, 'Requested')
    )
    db.commit()
    return redirect(url_for('collector_dashboard'))


@app.route('/collector/in_transit/<int:waste_id>', methods=['POST'])

def collector_in_transit(waste_id):
    if not require_role('collector'):
        return redirect(url_for('login'))

    db = get_db()
    db.execute(
        'UPDATE waste SET status = ?, in_transit_time = ? WHERE id = ? AND status = ?',
        ('In Transit', datetime.utcnow().isoformat(), waste_id, 'Picked')
    )
    db.commit()
    return redirect(url_for('collector_dashboard'))


@app.route('/disposal', methods=['GET'])
def disposal_dashboard():
    if not require_role('disposal'):
        return redirect(url_for('login'))

    db = get_db()
    records = db.execute(
        'SELECT waste.*, users.hospital_name FROM waste JOIN users ON waste.hospital_id = users.id '
        'WHERE waste.status = ? ORDER BY in_transit_time ASC',
        ('In Transit',)
    ).fetchall()
    return render_template('disposal.html', records=records, methods=DISPOSAL_METHODS)


@app.route('/disposal/confirm/<int:waste_id>', methods=['POST'])

def disposal_confirm(waste_id):
    if not require_role('disposal'):
        return redirect(url_for('login'))

    method = request.form.get('disposal_method')
    if method not in DISPOSAL_METHODS:
        flash('Invalid disposal method.')
        return redirect(url_for('disposal_dashboard'))

    db = get_db()
    db.execute(
        'UPDATE waste SET status = ?, disposal_method = ?, disposed_time = ? WHERE id = ? AND status = ?',
        ('Disposed', method, datetime.utcnow().isoformat(), waste_id, 'In Transit')
    )
    db.commit()
    return redirect(url_for('disposal_dashboard'))


@app.route('/admin')
def admin_dashboard():
    if not require_role('admin'):
        return redirect(url_for('login'))

    db = get_db()
    records = db.execute(
        'SELECT waste.*, users.hospital_name FROM waste JOIN users ON waste.hospital_id = users.id '
        'ORDER BY request_time DESC'
    ).fetchall()

    flagged = []
    now = datetime.utcnow()
    for record in records:
        flags = []
        request_time = datetime.fromisoformat(record['request_time'])
        if record['status'] != 'Disposed' and now - request_time > timedelta(days=2):
            flags.append('Delay')
        if record['status'] == 'Rejected':
            flags.append('Unsafe disposal')
        flagged.append((record, flags))

    return render_template('admin.html', records=flagged)


@app.route('/admin/data')
def admin_data():
    if not require_role('admin'):
        return jsonify({'error': 'unauthorized'}), 403

    db = get_db()
    hospitals = db.execute(
        'SELECT users.hospital_name AS name, SUM(waste.quantity) AS total '
        'FROM waste JOIN users ON waste.hospital_id = users.id '
        'GROUP BY waste.hospital_id'
    ).fetchall()

    types = db.execute(
        'SELECT waste_type AS type, SUM(quantity) AS total '
        'FROM waste GROUP BY waste_type'
    ).fetchall()

    totals = db.execute(
        'SELECT COUNT(*) AS count, SUM(quantity) AS total_qty FROM waste'
    ).fetchone()
    disposed = db.execute(
        'SELECT COUNT(*) AS count FROM waste WHERE status = ?',
        ('Disposed',)
    ).fetchone()
    pending = db.execute(
        'SELECT COUNT(*) AS count FROM waste WHERE status IN (?, ?, ?)',
        ('Requested', 'Picked', 'In Transit')
    ).fetchone()
    rejected = db.execute(
        'SELECT COUNT(*) AS count FROM waste WHERE status = ?',
        ('Rejected',)
    ).fetchone()

    now = datetime.utcnow()
    delay_count = 0
    for row in db.execute('SELECT request_time, status FROM waste').fetchall():
        request_time = datetime.fromisoformat(row['request_time'])
        if row['status'] != 'Disposed' and now - request_time > timedelta(days=2):
            delay_count += 1

    return jsonify({
        'hospitals': [{'name': row['name'], 'total': row['total'] or 0} for row in hospitals],
        'types': [{'type': row['type'], 'total': row['total'] or 0} for row in types],
        'kpis': {
            'total_requests': totals['count'] or 0,
            'total_waste': totals['total_qty'] or 0,
            'disposed': disposed['count'] or 0,
            'pending': pending['count'] or 0,
            'delays': delay_count,
            'unsafe': rejected['count'] or 0
        }
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))


