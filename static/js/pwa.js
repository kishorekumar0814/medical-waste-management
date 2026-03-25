let deferredPrompt;

const installBtn = () => document.getElementById('install-btn');

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault();
  deferredPrompt = event;
  const btn = installBtn();
  if (btn) {
    btn.style.display = 'inline-flex';
  }
});

window.addEventListener('appinstalled', () => {
  const btn = installBtn();
  if (btn) {
    btn.style.display = 'none';
  }
  deferredPrompt = null;
});

const registerServiceWorker = async () => {
  if ('serviceWorker' in navigator) {
    try {
      await navigator.serviceWorker.register('/static/sw.js');
    } catch (err) {
      console.error('Service worker registration failed', err);
    }
  }
};

const wireInstallButton = () => {
  const btn = installBtn();
  if (!btn) return;

  btn.addEventListener('click', async () => {
    if (!deferredPrompt) return;
    deferredPrompt.prompt();
    await deferredPrompt.userChoice;
    deferredPrompt = null;
    btn.style.display = 'none';
  });
};

registerServiceWorker();
wireInstallButton();
