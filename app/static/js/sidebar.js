// The app shell (templates/app_shell.html): today's date in the top bar, the menu drawer on narrow
// screens, and closing any open menu (the account menu, a row's "more" menu) on an outside click or Escape.
(function () {
  var shell = document.getElementById('dashLayout');
  if (!shell) return;
  var menuBtn = document.getElementById('menuBtn');
  var scrim = document.getElementById('scrim');
  var sidebar = document.getElementById('sideNav');

  var context = document.getElementById('topContext');
  if (context) {
    context.textContent = new Date().toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }).replace(/,/g, '');
  }

  function setNav(open) {
    shell.classList.toggle('nav-open', open);
    if (!menuBtn) return;
    menuBtn.setAttribute('aria-expanded', String(open));
    menuBtn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  }
  if (menuBtn) {
    menuBtn.addEventListener('click', function () {
      var open = !shell.classList.contains('nav-open');
      setNav(open);
      if (open && sidebar) { var first = sidebar.querySelector('.nav-link'); if (first) first.focus(); }
    });
  }
  if (scrim) scrim.addEventListener('click', function () { setNav(false); });

  document.addEventListener('click', function (e) {
    document.querySelectorAll('details.menu[open]').forEach(function (d) { if (!d.contains(e.target)) d.removeAttribute('open'); });
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    document.querySelectorAll('details.menu[open]').forEach(function (d) { d.removeAttribute('open'); d.querySelector('summary').focus(); });
    setNav(false);
  });

  // Success notices ("Your new password is saved.") go away after a while, and as soon as the
  // page switches view by its #hash, so they never sit above a screen they don't belong to.
  // Error notices stay until the page changes.
  var notices = document.querySelectorAll('.flash-list .flash-success');
  function clearNotices() {
    notices.forEach(function (n) {
      var list = n.parentNode;
      n.remove();
      if (list && !list.children.length) list.remove();
    });
    notices = [];
  }
  if (notices.length) {
    setTimeout(clearNotices, 8000);
    window.addEventListener('hashchange', clearNotices, { once: true });
  }
})();
