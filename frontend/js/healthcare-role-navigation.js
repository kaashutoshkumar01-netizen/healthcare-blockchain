/* Accessible mobile role navigation. Only operates inside the existing role views. */
(() => {
  'use strict';
  const roleViews = ['patient','doctor','lab','pharmacy','insurance','admin','research','account','ledger'];
  function addMobileToggles() {
    roleViews.forEach(role => {
      const view = document.getElementById(`view-${role}`);
      if (!view) return;
      const candidates = [...view.querySelectorAll('nav, aside, [role="navigation"]')];
      const sidebar = candidates.find(el => {
        if (el.closest('#sitenav')) return false;
        const links = [...el.querySelectorAll('a[href^="#"]')];
        return links.length >= 4;
      });
      if (!sidebar || sidebar.dataset.hbMobileReady === '1') return;
      sidebar.dataset.hbMobileReady = '1';
      sidebar.classList.add('hb-role-sidebar','hb-mobile-collapsible');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'hb-mobile-nav-toggle';
      button.textContent = '☰ Workspace menu';
      button.setAttribute('aria-expanded','false');
      button.setAttribute('aria-controls', `hb-mobile-nav-${role}`);
      sidebar.id = sidebar.id || `hb-mobile-nav-${role}`;
      button.addEventListener('click', () => {
        const open = sidebar.classList.toggle('hb-mobile-open');
        button.setAttribute('aria-expanded', String(open));
        button.textContent = open ? '✕ Close workspace menu' : '☰ Workspace menu';
      });
      sidebar.parentNode.insertBefore(button, sidebar);
      sidebar.addEventListener('click', event => {
        if (event.target.closest('a')) {
          sidebar.classList.remove('hb-mobile-open');
          button.setAttribute('aria-expanded','false');
          button.textContent = '☰ Workspace menu';
        }
      });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', addMobileToggles);
  else addMobileToggles();
  const observer = new MutationObserver(addMobileToggles);
  observer.observe(document.documentElement, {childList:true,subtree:true});
  window.addEventListener('resize', () => {
    if (window.innerWidth > 700) document.querySelectorAll('.hb-mobile-collapsible').forEach(el => el.classList.remove('hb-mobile-open'));
  });
})();
