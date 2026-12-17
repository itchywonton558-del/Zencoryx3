(() => {
  const pages = [...document.querySelectorAll('.page')];
  const links = [...document.querySelectorAll('[data-page]')];
  const crumb = document.getElementById('crumb-title');
  function showPage(name) {
    const page = document.getElementById(`page-${name}`) || document.getElementById('page-overview');
    pages.forEach(item => item.classList.toggle('active', item === page));
    links.forEach(link => link.classList.toggle('active', link.dataset.page === page.id.replace('page-', '')));
    crumb.textContent = page.dataset.title || 'Overview';
    document.title = `${crumb.textContent} — Northstar`;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  document.getElementById('navigation').addEventListener('click', event => {
    const link = event.target.closest('[data-page]');
    if (!link) return;
    event.preventDefault();
    const target = link.dataset.page;
    history.replaceState(null, '', `#${target}`);
    showPage(target);
  });
  document.querySelectorAll('[data-go]').forEach(button => button.addEventListener('click', () => {
    const target = button.dataset.go;
    history.replaceState(null, '', `#${target}`);
    showPage(target);
  }));
  document.querySelectorAll('.dismiss').forEach(button => button.addEventListener('click', () => button.closest('.alert').remove()));
  document.querySelectorAll('.segmented').forEach(group => group.addEventListener('click', event => {
    if (event.target.tagName !== 'BUTTON') return;
    group.querySelectorAll('button').forEach(button => button.classList.toggle('selected', button === event.target));
    // Deliberately does not imply data availability: this is a display filter only.
  }));
  document.getElementById('refresh').addEventListener('click', event => {
    event.currentTarget.style.transform = 'rotate(360deg)';
    setTimeout(() => { event.currentTarget.style.transition = 'transform .5s'; event.currentTarget.style.transform = ''; }, 10);
    const button = event.currentTarget;
    button.title = 'Local view refreshed — live feeds are not configured';
  });
  const date = new Intl.DateTimeFormat('en-SG', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date());
  document.getElementById('today').textContent = `${date} · UTC`;
  const initial = location.hash.replace('#', '');
  if (initial) showPage(initial);
})();
