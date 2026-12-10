// Clique tout seul sur « Nouvelle réservation » quand l'adresse se termine par #nouvelle-reservation
(function () {
  const MARK = '#nouvelle-reservation';
  function openForm() {
    if (location.hash !== MARK) return;
    let tries = 0;
    const timer = setInterval(() => {
      const btn = document.getElementById('add-reservation') || document.querySelector('[data-add-reservation-url]');
      tries++;
      if (btn) {
        clearInterval(timer);
        history.replaceState(null, '', location.pathname + location.search);
        btn.click();
      } else if (tries > 60) {
        clearInterval(timer);
      }
    }, 250);
  }
  openForm();
  window.addEventListener('hashchange', openForm);
})();

// Signale à l'extension que vous travaillez dans Amenitiz : la lecture automatique des réservations se met en pause
(function () {
  let last = 0;
  function actif(ev) {
    // 10/12/2026 : seulement une vraie personne devant l'écran (pas les onglets ouverts par les robots ni le chargement de la page)
    if (!ev || !ev.isTrusted || document.visibilityState !== 'visible') return;
    const now = Date.now();
    if (now - last < 5000) return;
    last = now;
    try { chrome.runtime.sendMessage({ amzActif: true }); } catch (e) {}
  }
  ['click', 'keydown', 'input', 'change', 'submit'].forEach(ev => document.addEventListener(ev, actif, true));
})();

// « 📅 Changer les dates » (page Accueil) : l'adresse finit par #changer-dates
// → ouvre tout seul la réservation trouvée, puis le formulaire « Modifier les dates de réservation »
(function () {
  const MARK = '#changer-dates';
  function go() {
    if (location.hash !== MARK) return;
    history.replaceState(null, '', location.pathname + location.search);
    let step = 0, tries = 0;
    const t = setInterval(() => {
      tries++;
      if (step === 0) {
        const l = document.querySelectorAll('[data-testid="open-reservation-sidepanel"]');
        if (l.length === 1) { l[0].click(); step = 1; tries = 0; }
        else if (l.length > 1 && tries > 8) { clearInterval(t); }
      } else if (step === 1) {
        const m = document.querySelector('[data-testid^="room-actions-"]');
        if (m) { m.click(); step = 2; tries = 0; }
      } else if (step === 2) {
        const e = document.querySelector('[data-testid^="room-action-edit-dates-"]');
        if (e) {
          e.click(); clearInterval(t);
          setTimeout(() => {
            const h = [...document.querySelectorAll('h1,h2,h3,h4,p,span,div')].find(x => x.children.length === 0 && /Modifiez les dates de r/.test(x.textContent));
            if (h) h.scrollIntoView({ block: 'start', behavior: 'smooth' });
          }, 900);
        }
      }
      if (tries > 80) clearInterval(t);
    }, 250);
  }
  go();
  window.addEventListener('hashchange', go);
})();
