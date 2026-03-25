const sidebarToggle = document.getElementById('sidebar-toggle');
const sidebarOverlay = document.getElementById('sidebar-overlay');

const closeSidebar = () => document.body.classList.remove('sidebar-open');

if (sidebarToggle) {
  sidebarToggle.addEventListener('click', () => {
    document.body.classList.toggle('sidebar-open');
  });
}

if (sidebarOverlay) {
  sidebarOverlay.addEventListener('click', closeSidebar);
}

window.addEventListener('resize', () => {
  if (window.innerWidth > 980) {
    closeSidebar();
  }
});
