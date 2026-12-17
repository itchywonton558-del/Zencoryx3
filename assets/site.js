document.addEventListener('DOMContentLoaded', () => {
  const refresh = document.querySelector('#refreshButton');
  if (refresh) refresh.addEventListener('click', () => {
    const old = refresh.innerHTML;
    refresh.textContent = 'Status checked';
    window.setTimeout(() => { refresh.innerHTML = old; }, 1800);
  });
  const filter = document.querySelector('#sportFilter');
  if (filter) filter.addEventListener('change', () => {
    const note = document.querySelector('.filter-note');
    if (note) note.textContent = filter.value === 'all' ? 'Nothing listed until validated' : `No verified ${filter.value} events`;
  });
  for (const control of document.querySelectorAll('#timeRange, #priceSide')) {
    control.addEventListener('change', () => {
      const message = document.querySelector('.chart-empty-message small');
      if (message) message.textContent = `${control.value} selected. No verified price history is available to plot.`;
    });
  }
});
