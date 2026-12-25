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
})();
