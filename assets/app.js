(() => {
  const sections = [...document.querySelectorAll('.page-section')];
  const navLinks = [...document.querySelectorAll('.nav-link')];
  const validIds = new Set(sections.map(section => section.id));

  function activate(id, updateHistory = false) {
    const target = validIds.has(id) ? id : 'overview';
    sections.forEach(section => {
      const active = section.id === target;
      section.classList.toggle('is-active', active);
      section.setAttribute('aria-hidden', String(!active));
    });
    navLinks.forEach(link => {
      const active = link.getAttribute('href') === `#${target}`;
      link.classList.toggle('active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
    if (updateHistory) history.pushState(null, '', `#${target}`);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  navLinks.forEach(link => link.addEventListener('click', event => {
    event.preventDefault();
    activate(link.hash.slice(1), true);
  }));
  window.addEventListener('popstate', () => activate(location.hash.slice(1)));
  activate(location.hash.slice(1));

  const rangeNames = { '1m': '1 minute', '5m': '5 minutes', '1h': '1 hour', '1d': '1 day' };
  document.querySelectorAll('.range-btn').forEach(button => button.addEventListener('click', () => {
    document.querySelectorAll('.range-btn').forEach(item => item.classList.toggle('selected', item === button));
    document.getElementById('range-label').textContent = rangeNames[button.dataset.range] || 'selected range';
  }));

  const refresh = document.getElementById('refresh-btn');
  if (refresh) refresh.addEventListener('click', () => {
    refresh.textContent = '↻ No feed configured';
    refresh.disabled = true;
    window.setTimeout(() => {
      refresh.textContent = '↻ Refresh status';
      refresh.disabled = false;
    }, 1800);
  });

  const topicFilter = document.getElementById('topic-filter');
  if (topicFilter) topicFilter.addEventListener('change', () => {
    document.getElementById('chart-title').textContent = topicFilter.value === 'all'
      ? 'Select a connected market'
      : `No ${topicFilter.options[topicFilter.selectedIndex].text.toLowerCase()} feed connected`;
  });
})();
