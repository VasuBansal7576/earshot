/* Opening the guide must never start audio, fetch a model or contact a guest. */
'use strict';
(() => {
  const get = id => document.getElementById('explore-' + id);
  const menu = document.getElementById('explore');
  const open = get('open'), field = get('query'), status = get('text');
  if (typeof menu.showModal !== 'function') return;

  const fold = text => text.normalize('NFKD').toLowerCase().replace(/(\d),(?=\d{3}\b)/g, '$1').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ').trim();
  const topics = Array.from(get('topics').querySelectorAll('button'));
  const destinations = Array.from(get('items').children).filter(row =>
    !row.hasAttribute('data-needs-guest') || document.body.dataset.local === '1'
  ).map(row => ({
    row, link: row.firstElementChild, groups: row.dataset.in.split(' '),
    text: fold([row.dataset.find, ...Array.from(row.firstElementChild.children, el => el.textContent)].join(' '))
  }));
  let topic = topics[0];
  let first;

  function show() {
    const words = fold(field.value).split(' ').filter(Boolean);
    const searching = !!field.value.trim();
    for (const b of topics) b.setAttribute('aria-pressed', String(!searching && b === topic));
    first = null;
    let count = 0;
    for (const {row, link, groups, text} of destinations) {
      const pass = searching ? words.length && words.every(part => text.includes(part)) : groups.includes(topic.dataset.topic);
      row.hidden = !pass;
      if (pass) {
        first ||= link;
        count++;
      }
    }
    status.textContent = !count ? 'No matches. Try “phone”, “meeting” or “delay”.' :
      searching ? count + (count === 1 ? ' result' : ' results') + ' across all topics' :
      topic === topics[0] ? 'Start at low volume. Nothing plays until you press play.' :
      topic.textContent + ' · ' + count + ' choices';
    get('items').scrollTop = 0;
  }

  function launch() {
    if (menu.open) return;
    pauseRoom();
    stopOther();
    field.value = '';
    topic = topics[0];
    show();
    menu.showModal();
    if (!matchMedia('(pointer:coarse)').matches) field.focus({preventScroll:true});
  }

  for (const b of topics) b.onclick = () => {
    topic = b;
    field.value = '';
    show();
  };
  field.oninput = show;
  field.onkeydown = e => {
    if (e.key === 'Enter' && !e.isComposing) {
      e.preventDefault();
      if (field.value.trim()) first?.click();
    }
  };
  // Dismiss before following a same-page fragment so the destination can receive focus.
  get('items').onclick = e => {
    const a = e.target.closest('a');
    if (!a || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    menu.close();
    if (a.getAttribute('href').startsWith('#')) {
      const dest = document.getElementById(a.hash.slice(1));
      if (dest && !dest.hasAttribute('tabindex')) {
        dest.tabIndex = -1;
        dest.addEventListener('blur', () => dest.removeAttribute('tabindex'), {once:true});
      }
      dest?.focus({preventScroll:true});
    }
  };
  get('close').onclick = () => menu.close();
  menu.onclick = e => {
    if (e.target !== menu) return;
    const box = menu.getBoundingClientRect();
    if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) menu.close();
  };
  open.onclick = launch;
  open.hidden = false;
})();
