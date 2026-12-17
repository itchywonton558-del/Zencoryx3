(() => {
  const menu = document.getElementById('menuToggle');
  const sidebar = document.getElementById('sidebar');
  menu?.addEventListener('click', () => {
    const open = sidebar.classList.toggle('open');
    menu.setAttribute('aria-expanded', String(open));
    menu.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
  });

  sidebar?.querySelectorAll('.nav-link').forEach((link) => {
    link.addEventListener('click', () => {
      sidebar.classList.remove('open');
      menu?.setAttribute('aria-expanded', 'false');
    });
  });

  const sourceSearch = document.getElementById('sourceSearch');
  const sourceRows = [...(document.querySelectorAll('#sourceTable tbody tr'))];
  const sourceCount = document.getElementById('sourceCount');
  const filterSources = () => {
    const query = (sourceSearch?.value || '').trim().toLowerCase();
    let visible = 0;
    sourceRows.forEach((row) => {
      const searchable = `${row.innerText} ${row.dataset.search || ''}`.toLowerCase();
      const show = !query || searchable.includes(query);
      row.hidden = !show;
      if (show) visible += 1;
    });
    if (sourceCount) sourceCount.textContent = `${visible} of ${sourceRows.length} sources`;
  };
  sourceSearch?.addEventListener('input', filterSources);

  const navLinks = [...document.querySelectorAll('.nav-link')];
  const sections = navLinks.map((link) => document.querySelector(link.getAttribute('href'))).filter(Boolean);
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (!visible) return;
      navLinks.forEach((link) => link.classList.toggle('active', link.getAttribute('href') === `#${visible.target.id}`));
    }, { rootMargin: '-15% 0px -70% 0px', threshold: [0, .15, .4] });
    sections.forEach((section) => observer.observe(section));
  }
})();
