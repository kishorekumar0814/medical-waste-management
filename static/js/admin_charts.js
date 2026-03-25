const animateCount = (element, value, decimals = 0) => {
  const duration = 900;
  const start = 0;
  const startTime = performance.now();

  const step = (now) => {
    const progress = Math.min((now - startTime) / duration, 1);
    const current = start + (value - start) * progress;
    element.textContent = current.toFixed(decimals);
    if (progress < 1) {
      requestAnimationFrame(step);
    }
  };

  requestAnimationFrame(step);
};

const loadCharts = async () => {
  try {
    const response = await fetch('/admin/data');
    if (!response.ok) return;
    const data = await response.json();

    const hospitalLabels = data.hospitals.map(item => item.name || 'Unknown');
    const hospitalTotals = data.hospitals.map(item => item.total);

    const typeLabels = data.types.map(item => item.type);
    const typeTotals = data.types.map(item => item.total);

    const kpis = data.kpis || {};
    document.querySelectorAll('[data-kpi]').forEach((el) => {
      const key = el.getAttribute('data-kpi');
      const rawValue = kpis[key] || 0;
      const decimals = key === 'total_waste' ? 1 : 0;
      animateCount(el, Number(rawValue), decimals);
    });

    const hospitalChartEl = document.getElementById('hospitalChart');
    if (hospitalChartEl) {
      new Chart(hospitalChartEl, {
        type: 'bar',
        data: {
          labels: hospitalLabels,
          datasets: [{
            label: 'Kg generated',
            data: hospitalTotals,
            backgroundColor: '#0f766e'
          }]
        },
        options: {
          responsive: true,
          plugins: { legend: { display: false } }
        }
      });
    }

    const typeChartEl = document.getElementById('typeChart');
    if (typeChartEl) {
      new Chart(typeChartEl, {
        type: 'doughnut',
        data: {
          labels: typeLabels,
          datasets: [{
            data: typeTotals,
            backgroundColor: ['#0f766e', '#f59e0b', '#b91c1c', '#4338ca']
          }]
        },
        options: {
          responsive: true,
          plugins: { legend: { position: 'bottom' } }
        }
      });
    }
  } catch (err) {
    console.error('Chart load failed', err);
  }
};

loadCharts();
