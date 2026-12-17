(() => {
  const now = new Date();
  const utcDate = new Intl.DateTimeFormat('en', { timeZone: 'UTC', weekday: 'short', year: 'numeric', month: 'short', day: '2-digit' }).format(now);
  document.getElementById('today-label').textContent = `${utcDate.toUpperCase()} · UTC`;
  document.getElementById('full-date').textContent = utcDate;

  const navLinks = [...document.querySelectorAll('[data-nav]')];
  const sections = [...document.querySelectorAll('.page-section')];
  const setActive = (id) => navLinks.forEach((link) => link.classList.toggle('active', link.dataset.nav === id));
  const observer = new IntersectionObserver((entries) => {
    const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
    if (visible) setActive(visible.target.id);
  }, { rootMargin: '-15% 0px -65% 0px', threshold: [0, 0.1, 0.4] });
  sections.forEach((section) => observer.observe(section));
  navLinks.forEach((link) => link.addEventListener('click', () => setActive(link.dataset.nav)));

  const refresh = document.getElementById('refresh-button');
  refresh.addEventListener('click', () => {
    const original = refresh.textContent;
    refresh.textContent = '×';
    refresh.title = 'No feed endpoint configured; nothing was refreshed.';
    window.setTimeout(() => { refresh.textContent = original; }, 1100);
  });

  const windowSelect = document.getElementById('window-select');
  windowSelect.addEventListener('change', () => {
    const chart = document.getElementById('price-chart');
    chart.setAttribute('aria-label', `Empty contract price chart for ${windowSelect.value}. No verified observations are available.`);
  });
  // Intentionally no chart points, market values, mock prices, or simulated picks are rendered.
})();
