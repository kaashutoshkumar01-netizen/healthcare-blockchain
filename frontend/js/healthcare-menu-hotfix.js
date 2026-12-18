/* Robust global menu toggle: delegated click handling survives app view rerenders. */
(() => {
  'use strict';
  const get = () => ({
    header: document.querySelector('body > header'),
    button: document.querySelector('body > header .menu-btn'),
    nav: document.querySelector('body > header #sitenav')
  });
  const close = () => {
    const {button, nav} = get();
    if (!button || !nav) return;
    nav.classList.remove('open');
    button.setAttribute('aria-expanded', 'false');
  };
  document.addEventListener('click', (event) => {
    const {button, nav} = get();
    if (!button || !nav) return;
    if (event.target.closest('body > header .menu-btn')) {
      event.preventDefault();
      const opening = !nav.classList.contains('open');
      nav.classList.toggle('open', opening);
      button.setAttribute('aria-expanded', String(opening));
      return;
    }
    if (nav.contains(event.target) && event.target.closest('a,button')) close();
    else if (!nav.contains(event.target) && !button.contains(event.target)) close();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') close();
  });
  window.addEventListener('resize', () => {
    if (window.innerWidth > 1200) close();
  });
})();
