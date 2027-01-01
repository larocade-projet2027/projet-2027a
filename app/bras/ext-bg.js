// Toutes les 30 secondes : récupère la liste des réservations d'Amenitiz (Chrome est déjà connecté)
// et l'envoie à la page Accueil La Rocade (sur cet ordinateur uniquement).
const HOTELS = { rocade: 'https://hotel-la-rocade.amenitiz.io', metairie: 'https://hotel-la-metairie.amenitiz.io' };
const LOCAL = 'http://localhost:8767';

function fr(d) { return String(d.getDate()).padStart(2, '0') + '/' + String(d.getMonth() + 1).padStart(2, '0') + '/' + d.getFullYear(); }

async function etat(msg, h) {
  try { await fetch(LOCAL + '/api/import-etat?h=' + h, { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'text/plain' }, body: msg }); } catch (e) {}
}

// 23/12/2026 : cet ordinateur est-il connecte a Amenitiz ? (vu a chaque lecture, toutes les 30 secondes)
// Pas connecte = il ne prend AUCUN ordre du Coeur : l'ordre reste au Coeur, et l'autre ordinateur connecte (etage de La Metairie) le fait.
const amzConnecte = {};

async function synchroHotel(h, AMZ) {
  amzConnecte[h] = false;
  const from = new Date(); from.setDate(from.getDate() - 1);
  const to = new Date(); to.setDate(to.getDate() + 400);
  const p = new URLSearchParams({
    'search[search_term]': '', 'search[date_range]': 'custom', 'search[custom_date_range]': 'departure_date',
    'search[custom_arrival_date]': fr(from), 'search[custom_departure_date]': fr(to), 'search[sort_by]': 'arrival_date'
  });
  let r;
  try { r = await fetch(AMZ + '/fr/admin/reservations-export.xlsx?' + p.toString(), { credentials: 'include', cache: 'no-store' }); }
  catch (e) { await etat('Amenitiz injoignable (internet ?)', h); return; }
  const type = r.headers.get('content-type') || '';
  if (!r.ok || !/xlsx|spreadsheet|octet/i.test(type)) { await etat('Pas connecté à Amenitiz dans Chrome (reconnectez-vous)', h); return; }
  amzConnecte[h] = true;
  const buf = await r.arrayBuffer();
  try {
    await fetch(LOCAL + '/api/import?h=' + h, { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'application/octet-stream' }, body: buf });
    await etat('OK', h);
  } catch (e) { /* page Accueil arrêtée : le gardien la relance */ }
  try { await personnesExpedia(h, AMZ); } catch (e) { console.log('[La Rocade] adultes Expedia', e); }
}

// 30/12/2026 (chambre 146) : Expedia n'envoie pas la taxe de séjour. On lit le nombre d'adultes dans Amenitiz pour que la facture la compte.
async function personnesExpedia(h, AMZ) {
  const l = await (await fetch(LOCAL + '/api/personnes-manquantes?h=' + h, { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'text/plain' }, body: 'liste' })).json();
  if (!Array.isArray(l)) return;
  for (const ref of l) {
    const t = await (await fetch(AMZ + '/fr/admin/inject-reservations?' + new URLSearchParams({ 'search[search_term]': ref }), { credentials: 'include', headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/javascript, */*' } })).text();
    for (const id of [...new Set([...t.matchAll(/booking_(\d+)/g)].map(m => m[1]))].slice(0, 3)) {
      const b = (await (await fetch(AMZ + '/fr/api/v1/bookings/' + id, { credentials: 'include', headers: { Accept: 'application/json' } })).json()).data;
      if (!b || String(b.reference) !== String(ref)) continue;
      const n = (b.booked_rooms || []).reduce((s, x) => s + (Number(x.total_adult) || 0), 0);
      if (n > 0) await fetch(LOCAL + '/api/personnes?h=' + h, { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'text/plain' }, body: ref + ';' + n });
      break;
    }
  }
}

// Pause pendant que vous travaillez dans Amenitiz (sinon la lecture de l'autre hôtel casse votre réservation en cours)
let amzActif = 0;
chrome.runtime.onMessage.addListener((m) => { if (m && m.amzActif) amzActif = Date.now(); });
const PAUSE_MS = 3 * 60 * 1000;

async function synchro() {
  if (Date.now() - amzActif < PAUSE_MS) {
    for (const h of Object.keys(HOTELS)) { await etat('PAUSE', h); }
  } else {
    for (const h of Object.keys(HOTELS)) { await synchroHotel(h, HOTELS[h]); }
  }
  try { await vfJobs(); } catch (e) { console.log('[La Rocade] erreur factures', e); vfBusy = false; }
  if (Date.now() - amzActif >= PAUSE_MS && amzConnecte.rocade) {
    try { await robotAmenitiz(); } catch (e) { console.log('[La Rocade] erreur robot Amenitiz', e); robotBusy = false; }
    // 10/12/2026 : ordres du Coeur : creer les reservations 115 / Departement, puis ranger le planning sur les vraies chambres
    try { const k = await lireCle(); if (k) { await robotPec(P27, k); await robotLignes(P27, k); await robotRecherche(P27, k); } } catch (e) { console.log('[La Rocade] erreur robots du Coeur', e); robotPecOccupe = false; robotLignesOccupe = false; robotRechercheOccupe = false; }
  }
}

// ----- Factures automatiques VosFactures (avec la connexion VosFactures de Chrome, sans code secret) -----
const VF = 'https://cordes.vosfactures.fr';
let vfBusy = false;
function waitLoaded(id) {
  return new Promise((res) => {
    const t = setTimeout(res, 25000);
    chrome.tabs.onUpdated.addListener(function l(tid, info) {
      if (tid === id && info.status === 'complete') { clearTimeout(t); chrome.tabs.onUpdated.removeListener(l); res(); }
    });
  });
}
// exécuté dans la page VosFactures (même origine, connexion de Chrome)
async function vfDo(method, path, body) {
  const m = document.querySelector('meta[name=csrf-token]');
  if (!m || /\/login/.test(location.pathname)) return { ok: false, erreur: 'Pas connecté à VosFactures dans Chrome' };
  const r = await fetch(path, { method, headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRF-Token': m.content }, body: JSON.stringify(body) });
  let j = null; try { j = await r.json(); } catch (e) {}
  if (!j || !j.id) return { ok: false, erreur: 'VosFactures a répondu ' + r.status + ' ' + (j ? JSON.stringify(j).slice(0, 300) : '') };
  return { ok: true, id: j.id, number: j.number, token: j.token, positions: (j.positions || []).map(p => p.id), ttc: j.price_gross };
}
// 23/12/2026 : VosFactures deconnecte = on laisse les factures dans la file (avant : 3 essais rates puis facture retiree)
async function vfEtat() {
  try {
    const r = await fetch(VF + '/invoices.json?per_page=1', { credentials: 'include', cache: 'no-store' });
    const t = await r.text();
    return (!r.ok || /identifier|login/i.test(t.slice(0, 400))) ? 'deconnecte' : 'ok';
  } catch (e) { return 'erreur'; }
}
async function vfJobs() {
  if (vfBusy) return;
  if (await vfEtat() !== 'ok') { console.log('[La Rocade] VosFactures pas connecté : factures gardées dans la file'); return; }
  let jobs;
  try {
    const rj = await fetch(LOCAL + '/api/vf-jobs', { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'text/plain' }, body: 'jobs' });
    jobs = await rj.json();
  } catch (e) { console.log('[La Rocade] factures : pas de réponse du logiciel', e); return; }
  console.log('[La Rocade] factures à faire :', Array.isArray(jobs) ? jobs.length : jobs);
  if (!Array.isArray(jobs) || !jobs.length) return;
  vfBusy = true;
  let tab = null;
  try {
    tab = await chrome.tabs.create({ url: VF + '/invoices', active: false });
    await waitLoaded(tab.id);
    for (const j of jobs) {
      let res;
      try {
        const out = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: vfDo, args: [j.method, j.path, j.body] });
        res = (out && out[0] && out[0].result) || { ok: false, erreur: 'pas de réponse' };
      } catch (e) { res = { ok: false, erreur: String(e) }; }
      console.log('[La Rocade] résultat facture', j.jobId, res);
      res.jobId = j.jobId;
      try { await fetch(LOCAL + '/api/vf-resultat', { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'application/json' }, body: JSON.stringify(res) }); } catch (e) {}
    }
  } finally {
    if (tab) { try { await chrome.tabs.remove(tab.id); } catch (e) {} }
    vfBusy = false;
  }
}


// ----- Onglets de service : Amenitiz + VosFactures restent TOUJOURS ouverts (fenêtre réduite, derrière) -----
// Toutes les 30 secondes : si un de ces onglets a été fermé (ou toute la fenêtre), il est rouvert tout seul,
// dans une fenêtre Chrome réduite (pas visible). Les onglets que vous ouvrez vous-même ne sont jamais touchés.
const SERVICE = [
  { cle: 'amz-rocade', url: HOTELS.rocade + '/fr/admin/dashboard', motif: HOTELS.rocade + '/*' },
  { cle: 'vosfactures', url: VF + '/invoices', motif: VF + '/*' }
];
let serviceWin = null, serviceBusy = false;
const ouvertsLe = {};
async function fenetreService() {
  if (serviceWin !== null) { try { await chrome.windows.get(serviceWin); return serviceWin; } catch (e) { serviceWin = null; } }
  const w = await chrome.windows.create({ focused: false, state: 'minimized' });
  serviceWin = w.id;
  return serviceWin;
}
async function gardeOnglets() {
  if (serviceBusy) return;
  serviceBusy = true;
  try {
    for (const s of SERVICE) {
      const tabs = await chrome.tabs.query({ url: s.motif });
      if (tabs.length) {
        // garder la session vivante : on recharge l'onglet de service toutes les 2 heures
        const t = tabs.find(x => x.pinned) || tabs[0];
        if (t.pinned && ouvertsLe[s.cle] && Date.now() - ouvertsLe[s.cle] > 2 * 3600 * 1000 && !t.active) {
          try { await chrome.tabs.reload(t.id); } catch (e) {}
          ouvertsLe[s.cle] = Date.now();
        }
        continue;
      }
      const wid = await fenetreService();
      const nt = await chrome.tabs.create({ windowId: wid, url: s.url, active: false, pinned: true });
      ouvertsLe[s.cle] = Date.now();
      // la fenêtre créée vide contient un onglet « Nouvel onglet » : on l'enlève
      try { const autres = await chrome.tabs.query({ windowId: wid }); for (const a of autres) { if (a.id !== nt.id && !a.pinned && (!a.url || a.url.startsWith('chrome://newtab'))) await chrome.tabs.remove(a.id); } } catch (e) {}
      try { await chrome.windows.update(wid, { state: 'minimized', focused: false }); } catch (e) {}
      console.log('[La Rocade] onglet de service rouvert :', s.cle);
    }
  } catch (e) { console.log('[La Rocade] gardien des onglets', e); }
  finally { serviceBusy = false; }
}

function demarrer() {
  chrome.alarms.create('synchro', { periodInMinutes: 0.5 });
  gardeOnglets();
  synchro();
}
chrome.runtime.onInstalled.addListener(demarrer);
chrome.runtime.onStartup.addListener(demarrer);
chrome.alarms.onAlarm.addListener((a) => { if (a.name === 'synchro') { gardeOnglets(); synchro(); } });
gardeOnglets();

// Mise à jour automatique : si une nouvelle version de l'extension est installée sur l'ordinateur,
// l'extension se recharge toute seule (au plus une fois toutes les 10 minutes)
async function verifierMiseAJour() {
  try {
    const r = await fetch(LOCAL + '/api/ext-version', { cache: 'no-store' });
    if (!r.ok) return;
    const j = await r.json();
    const actuelle = chrome.runtime.getManifest().version;
    if (!j.version || j.version === actuelle) return;
    const s = await chrome.storage.local.get('dernierRechargement');
    if (s.dernierRechargement && Date.now() - s.dernierRechargement < 10 * 60 * 1000) return;
    await chrome.storage.local.set({ dernierRechargement: Date.now() });
    console.log('[La Rocade] nouvelle version ' + j.version + ' : rechargement');
    chrome.runtime.reload();
  } catch (e) {}
}
chrome.alarms.create('maj-extension', { periodInMinutes: 1 });
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'maj-extension') verifierMiseAJour(); });

// Veille des connexions (toutes les 2 minutes) : garde la session VosFactures active
// et prévient la page de l'hôtel si VosFactures est déconnecté
async function veilleSessions() {
  const res = { vosfactures: await vfEtat() };
  res.version = chrome.runtime.getManifest().version;
  try { await fetch(LOCAL + '/api/sessions', { method: 'POST', headers: { 'X-LaRocade': 'extension', 'Content-Type': 'application/json' }, body: JSON.stringify(res) }); } catch (e) {}
}
chrome.alarms.create('veille-sessions', { periodInMinutes: 2 });
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'veille-sessions') veilleSessions(); });
veilleSessions();


// ----- Robot Amenitiz : change les dates de départ demandées par le serveur Projet 2027 -----
// Le serveur (contrôle 115 / Département) dit quelle réservation et quelle nouvelle date de départ.
// Le robot ouvre la réservation dans un onglet de service, change SEULEMENT la date de départ, vérifie,
// et rend le résultat au serveur. S'il n'y arrive pas (chambre non allouée, dates refusées…), il le dit :
// Claude ou Ivo le font alors à la main.
const P27 = 'https://200-234-73-222.sslip.io';
let robotBusy = false, cleP27 = null;
async function lireCle() {
  if (cleP27) return cleP27;
  try { const r = await fetch(chrome.runtime.getURL('cle.txt')); if (r.ok) cleP27 = (await r.text()).trim(); } catch (e) {}
  return cleP27;
}
// exécuté DANS la page Amenitiz de la réservation
async function amzChangerDepart(cible, essai, chambre) {
  const w = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s);
  async function attendre(f, ms) { for (let i = 0; i < ms / 250; i++) { const x = f(); if (x) return x; await w(250); } return null; }
  // 21/12/2026 : Amenitiz enleve parfois la chambre de la reservation (surbooking) : on la remet sur la chambre choisie par le Coeur
  const boutonAllouer = () => [...document.querySelectorAll('button')].find(b => /allouer à une chambre/i.test(b.textContent) && b.offsetParent !== null);
  async function allouer() {
    if (!chambre) return false;
    const b = boutonAllouer(); if (!b) return false;
    b.click();
    const sel = await attendre(() => [...document.querySelectorAll('select')].find(x => [...x.options].some(o => o.textContent.trim() === String(chambre))), 8000);
    if (!sel) return false;
    const opt = [...sel.options].find(o => o.textContent.trim() === String(chambre));
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(sel, opt.value);
    sel.dispatchEvent(new Event('change', { bubbles: true })); sel.dispatchEvent(new Event('input', { bubbles: true }));
    await w(800);
    const ok = await attendre(() => [...document.querySelectorAll('button')].find(x => /^changer de logement$/i.test(x.textContent.trim()) && !x.disabled), 5000);
    if (!ok) return false;
    ok.click();
    return !!(await attendre(() => q('[data-testid^="room-actions-"]'), 20000));
  }
  const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  const [jj, mm, aa] = cible.split('/').map(Number);
  const liens = await attendre(() => { const l = document.querySelectorAll('[data-testid="open-reservation-sidepanel"]'); return l.length ? l : null; }, 15000);
  if (!liens) return { ok: false, info: 'réservation introuvable dans Amenitiz' };
  if (liens.length !== 1) return { ok: false, info: 'plusieurs réservations trouvées' };
  liens[0].click();
  // on attend la carte de la chambre (bouton « Actions sur la chambre ») OU le bouton « Allouer à une chambre » (jusqu'a 20 s)
  await attendre(() => q('[data-testid^="room-actions-"]') || boutonAllouer(), 20000);
  await w(800);
  if (!q('[data-testid^="room-actions-"]') && boutonAllouer()) {
    if (!(await allouer())) return { ok: false, info: 'réservation pas allouée à une chambre et chambre ' + (chambre || '?') + ' impossible à remettre' };
    await w(1000);
  }
  const menus = document.querySelectorAll('[data-testid^="room-actions-"]');
  if (!menus.length) return { ok: false, info: 'carte de la chambre introuvable (page Amenitiz pas chargée)' };
  if (menus.length > 1) return { ok: false, info: 'plusieurs chambres dans la réservation : à faire à la main' };
  menus[0].click();
  const item = await attendre(() => q('[data-testid^="room-action-edit-dates-"]'), 6000);
  if (!item) return { ok: false, info: 'menu « Modifier les dates » introuvable' };
  item.click();
  const dep = await attendre(() => q('[data-testid="edit-dates-departure"]'), 8000);
  if (!dep) return { ok: false, info: 'formulaire des dates introuvable' };
  const avant = dep.value;
  dep.click(); dep.focus();
  const today = await attendre(() => [...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Today' && b.offsetParent !== null), 5000);
  if (!today) return { ok: false, info: 'calendrier introuvable' };
  let cal = today; for (let i = 0; i < 8; i++) { cal = cal.parentElement; if (cal.querySelectorAll('span,div,button').length > 40) break; }
  for (let n = 0; n < 30; n++) {
    const bs = [...cal.querySelectorAll('button')];
    const titre = bs.find(b => /^[a-zéû]+ \d{4}$/i.test(b.textContent.trim()));
    if (!titre) return { ok: false, info: 'mois du calendrier illisible' };
    const [mo, an] = titre.textContent.trim().toLowerCase().split(' ');
    const diff = (aa - Number(an)) * 12 + (mm - 1 - MOIS.indexOf(mo));
    if (diff === 0) break;
    const i = bs.indexOf(titre);
    (diff > 0 ? bs[i + 1] : bs[i - 1]).click();
    await w(400);
  }
  const jours = [...cal.querySelectorAll('button')].filter(b => /^\d{1,2}$/.test(b.textContent.trim()));
  const i1 = jours.findIndex(b => b.textContent.trim() === '1');
  const jour = jours[i1 + jj - 1];
  if (!jour || jour.textContent.trim() !== String(jj)) return { ok: false, info: 'jour introuvable dans le calendrier' };
  jour.click(); await w(700);
  const voulu = jj + ' ' + MOIS[mm - 1] + ' ' + aa;
  if (dep.value.trim() !== voulu) { q('[data-testid="edit-dates-cancel"]')?.click(); return { ok: false, info: 'date choisie différente (' + dep.value + ')' }; }
  const arr = q('[data-testid="edit-dates-arrival"]').value;
  q('[data-testid="edit-dates-check"]').click();
  const rep = await attendre(() => q('[data-testid="edit-dates-confirm"]') || [...document.querySelectorAll('[data-testid^="edit-dates-"]')].find(e => /indisponible|pas disponible|non disponible|complet|impossible|erreur/i.test(e.textContent)), 20000);
  if (!rep || rep.getAttribute('data-testid') !== 'edit-dates-confirm') {
    const msg = rep ? rep.textContent.trim().replace(/\s+/g, ' ').slice(0, 120) : 'pas de réponse d’Amenitiz';
    q('[data-testid="edit-dates-cancel"]')?.click();
    return { ok: false, info: 'Amenitiz refuse : ' + msg };
  }
  if (q('[data-testid="edit-dates-arrival"]').value !== arr) { q('[data-testid="edit-dates-cancel"]')?.click(); return { ok: false, info: 'la date d’arrivée a bougé : annulé' }; }
  if (essai) { q('[data-testid="edit-dates-cancel"]')?.click(); return { ok: true, info: 'ESSAI (rien changé) : Amenitiz accepterait ' + avant + ' → ' + voulu }; }
  rep.click();
  // la confirmation peut prendre 20 s pour un long sejour
  const estBon = () => {
    const d = q('[data-testid^="room-card-departure-"]'); const t = d ? d.textContent.toLowerCase() : '';
    return t.includes(MOIS[mm - 1]) && t.includes(String(aa)) && new RegExp('\\b0?' + jj + '\\b').test(t);
  };
  await attendre(() => estBon() || (boutonAllouer() && !q('[data-testid="edit-dates-confirm"]')), 30000);
  let remise = '';
  if (!q('[data-testid^="room-actions-"]') && boutonAllouer()) { remise = (await allouer()) ? ' (chambre ' + chambre + ' remise)' : ' (ATTENTION : chambre enlevée par Amenitiz, pas remise)'; }
  const d = q('[data-testid^="room-card-departure-"]');
  const txt = d ? d.textContent.toLowerCase() : '';
  const bon = estBon();
  return bon ? { ok: !/ATTENTION/.test(remise), info: 'départ changé : ' + avant + ' → ' + voulu + remise } : { ok: false, info: 'changement pas confirmé (à vérifier : ' + txt.trim().slice(0, 60) + ')' + remise };
}
async function robotAmenitiz() {
  if (robotBusy) return;
  const cle = await lireCle(); if (!cle) return;
  let jobs = [];
  try { const r = await fetch(P27 + '/api/amz/jobs?cle=' + encodeURIComponent(cle), { cache: 'no-store' }); jobs = (await r.json()).jobs || []; } catch (e) { return; }
  if (!jobs.length) return;
  robotBusy = true;
  try {
    const wid = await fenetreService();
    for (const j of jobs) {
      let res = { ok: false, info: 'erreur' }, tab = null;
      try {
        tab = await chrome.tabs.create({ windowId: wid, url: HOTELS.rocade + '/fr/admin/reservations?search%5Bsearch_term%5D=' + encodeURIComponent(j.id), active: false });
        await waitLoaded(tab.id);
        const out = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: amzChangerDepart, args: [j.apres, false, j.chambre || ''] });
        res = (out && out[0] && out[0].result) || { ok: false, info: 'pas de réponse de la page' };
        if (/sign_in|users\/sign/.test((await chrome.tabs.get(tab.id)).url || '')) res = { ok: false, info: 'Chrome n’est plus connecté à Amenitiz' };
      } catch (e) { res = { ok: false, info: String(e).slice(0, 150) }; }
      finally { if (tab) { try { await chrome.tabs.remove(tab.id); } catch (e) {} } }
      console.log('[La Rocade] robot Amenitiz', j.qui, res);
      try { await fetch(P27 + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify({ cle, action: j.cle, ok: res.ok, info: res.info }) }); } catch (e) {}
    }
  } finally { robotBusy = false; }
}


// ===== Robots du Coeur (copie de ordinateurs/robot-amenitiz-pec.js du Projet 2027) =====
// Projet 2027 - Robot Amenitiz : cree les reservations 115 / Departement / Prefecture lues dans les e-mails par le serveur.
// Inclus dans l'extension Chrome de l'ordinateur de Pamiers (bg.js, version 3.8 du 10/12/2026), appele toutes les 30 secondes :
//   robotPec(P27, cle)
// La creation se fait DANS un onglet Amenitiz (meme origine : Amenitiz accepte la demande), jamais depuis l'extension directement.
// Regles (Ivo, 09/12/2026) :
//  - jamais de doublon : on cherche d'abord le nom dans Amenitiz ; s'il a deja une reservation qui couvre ces nuits, on ne cree rien ;
//  - chambre choisie par le serveur (jamais de bungalow), ecrite au debut du commentaire ;
//  - pas d'e-mail de confirmation envoye au client.
let robotPecOccupe = false;

// Execute dans la page Amenitiz (tout doit etre a l'interieur de la fonction)
async function amzCreerPage(j) {
  const json = async (chemin, options) => {
    const r = await fetch(chemin, Object.assign({ credentials: 'include', cache: 'no-store', headers: { Accept: 'application/json' } }, options || {}));
    const t = await r.text(); let x = null; try { x = JSON.parse(t); } catch (e) {}
    if (!r.ok) throw new Error('Amenitiz a répondu ' + r.status + ' ' + t.slice(0, 150));
    return x;
  };
  try {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (!meta || /sign_in/.test(location.href)) return { ok: false, info: 'Chrome n\'est pas connecté à Amenitiz' };
    // 1. deja la ? (meme nom, sejour qui touche ces nuits, pas annule)
    const t = await (await fetch('/fr/admin/inject-reservations?' + new URLSearchParams({ 'search[search_term]': j.nom.split(' ')[0] }),
      { headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/javascript, */*' } })).text();
    const ids = [...new Set([...t.matchAll(/booking_(\d+)/g)].map(m => m[1]))].slice(0, 30);
    for (const id of ids) {
      const b = (await json('/fr/api/v1/bookings/' + id)).data || {};
      // 01/01/2027 : réservation payée sur notre site : un client du même nom ne suffit pas, il faut la même chambre et les mêmes dates
      if (j.site && !(b.arrival_date === j.arrivee && b.departure_date === j.depart && (b.booked_rooms || []).some(x => String(x.individual_room_display) === String(j.chambre)))) continue;
      if (b.status !== 'cancelled' && b.arrival_date < j.depart && b.departure_date > j.arrivee) return { ok: true, info: 'déjà dans Amenitiz (rien créé, réf. ' + b.reference + ')' };
    }
    // 2. une chambre libre : celle choisie par le serveur, sinon une Superieure
    const dispo = await json('/fr/api/v1/manual_bookings/v2/wizard/availability?' + new URLSearchParams({ arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: '1217', new_manual_booking: 'true' }));
    const types = Object.values(dispo.rooms || {}).filter(x => x.available > 0 && (x.individual_rooms || []).length);
    const exact = types.find(x => x.individual_rooms.some(r => String(r.number) === String(j.chambre)));
    // 14/12/2026 (Ivo) : si la chambre choisie par le Coeur n'est plus libre, une chambre assez grande pour le nombre de personnes,
    // la plus petite possible (jamais une familiale pour une personne seule), jamais Premium / PMR / bungalow.
    const nbp = (j.personnes || ((j.adultes || 1) + (j.enfants || 0)));
    const bungalow = r => Number(r.number) >= 161 && Number(r.number) <= 167;
    const pourClients = r => j.organisme === '115' && Number(r.number) === 151; // la 151 est pour les clients (Ivo, 30/12/2026)
    const ok = types.filter(x => !/Premium|PMR/i.test(x.name) && (x.max_adults || 2) >= nbp && x.individual_rooms.some(r => !bungalow(r) && !pourClients(r)))
      .sort((a, b) => (a.max_adults || 2) - (b.max_adults || 2));
    // 30/12/2026 (Ivo) : 5 personnes et plus du 115 -> bungalow 161 ; s'il n'est pas libre, jamais une chambre des clients a la place.
    if (!exact && bungalow({ number: j.chambre })) return { ok: false, info: 'chambre ' + j.chambre + ' pas libre dans Amenitiz : rien créé' };
    // payée sur notre site : la chambre choisie, sinon une autre du MÊME type, jamais un autre type
    const duType = r => (j.numeros || []).map(String).includes(String(r.number));
    const pref = exact || (j.site ? types.find(x => x.individual_rooms.some(duType)) : ok[0]);
    if (!pref) return { ok: false, info: 'Amenitiz : aucune chambre disponible pour ces dates' };
    const ir = (pref.individual_rooms.find(r => String(r.number) === String(j.chambre)) || pref.individual_rooms.find(j.site ? duType : r => !bungalow(r) && !pourClients(r)));
    // 3. creation (sans e-mail au client)
    const corps = { booking: { arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: 1217,
      client: { first_name: j.prenom || '-', last_name: j.organisme === 'IVO' ? j.nom : j.nom + ' ' + (j.organisme === 'CD' ? 'Conseil Départemental' : j.organisme === 'PREF' ? 'Préfecture' : j.organisme === 'AGODA' ? 'Agoda' : '115'), client_type: 'human' },
      rooms: [{ room_id: pref.id, individual_room_id: ir.id, arrival_date: j.arrivee, departure_date: j.depart,
        total_adult: Math.min(j.adultes || 1, pref.max_adults || 2), total_children: 0, children_ages: [], total_price_override: (/^(AGODA|IVO)$/.test(j.organisme) && j.prix) ? Number(j.prix) : null, extras: [] }],
      email_dispatch: { confirmation: false, payment_link: false, sepa: false, confirmation_language: '' } }, new_manual_booking: true };
    // 20/12/2026 : Agoda = prix paye par Agoda (si Amenitiz refuse ce prix, on recree au prix normal)
    const envoyer = () => json('/fr/api/v1/manual_bookings/v2/bookings', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRF-Token': meta.content }, body: JSON.stringify(corps) });
    let res;
    if (j.site) { corps.booking.client.phone = j.tel; corps.booking.client.email = j.mail; }
    try { res = await envoyer(); }
    catch (e) {
      if (j.site) { delete corps.booking.client.phone; delete corps.booking.client.email; res = await envoyer().catch(() => null); } // téléphone refusé : le Cœur le garde de son côté
      if (!res) { if (corps.booking.rooms[0].total_price_override == null) throw e; corps.booking.rooms[0].total_price_override = null; res = await envoyer(); } }
    return { ok: true, ref: String(res.booking_uuid || ''), chambre: String(ir.number), info: 'créé dans Amenitiz (réf. ' + (res.booking_uuid || res.booking_id) + '), ligne ' + ir.number };
  } catch (e) { return { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
}

async function robotPec(SERVEUR, CLE) {
  if (robotPecOccupe) return;
  robotPecOccupe = true;
  try {
    const r = await fetch(SERVEUR + '/api/amz/jobs2?ivo=1&site=1&cle=' + encodeURIComponent(CLE), { cache: 'no-store' });
    if (!r.ok) return;
    const jobs = (await r.json()).jobs || [];
    if (!jobs.length) return;
    const wid = await fenetreService();
    for (const j of jobs) {
      let res = { ok: false, info: 'erreur' }, tab = null;
      try {
        tab = await chrome.tabs.create({ windowId: wid, url: 'https://hotel-la-rocade.amenitiz.io/fr/admin/reservations', active: false });
        await waitLoaded(tab.id);
        const out = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: amzCreerPage, args: [j] });
        res = (out && out[0] && out[0].result) || { ok: false, info: 'pas de réponse de la page' };
      } catch (e) { res = { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
      finally { if (tab) { try { await chrome.tabs.remove(tab.id); } catch (e) {} } }
      // commentaire sur la page Accueil de Pamiers (lu par les factures, la feuille du menage et le Coeur)
      if (res.ok && res.ref) {
        // le numero au debut du commentaire = la chambre vraiment donnee par Amenitiz (14/12/2026)
        // 28/12/2026 : chambre dite par Ivo (chambre_fixe) -> jamais changee ; le Coeur remet ensuite la ligne du planning dessus
        const com = res.chambre && !j.chambre_fixe ? String(j.commentaire || '').replace(/^\s*(\d{3}|\?)/, res.chambre) : j.commentaire;
        try { await fetch('http://localhost:8767/api/commentaire?hotel=rocade', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: res.ref, texte: com }) }); } catch (e) {}
      }
      console.log('[Projet 2027] robot 115/Département', j.nom, res);
      await fetch(SERVEUR + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' },
        body: JSON.stringify({ cle: CLE, action: j.cle, ok: res.ok, info: res.info }) });
    }
  } catch (e) { console.log('[Projet 2027] robot 115/Département : erreur', e); }
  finally { robotPecOccupe = false; }
}

// ===== 10/12/2026 : planning Amenitiz remis sur les vraies chambres (ordres du Coeur, /api/amz/jobs3) =====
// Le surbooking affiche par Amenitiz n'a pas d'importance (decision d'Ivo) : c'est le Coeur qui gere les chambres.
let robotLignesOccupe = false;

// Execute dans la page Amenitiz : met la reservation « ref » sur la ligne « chambre »
async function amzLignePage(ref, chambre, lignes) {
  try {
    const jeton = (document.querySelector('meta[name="csrf-token"]') || {}).content;
    if (!jeton || /sign_in/.test(location.href)) return { ok: false, info: 'Chrome n\'est pas connecté à Amenitiz' };
    const t = await (await fetch('/fr/admin/inject-reservations?' + new URLSearchParams({ 'search[search_term]': ref }),
      { headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/javascript, */*' } })).text();
    const ids = [...new Set([...t.matchAll(/booking_(\d+)/g)].map(m => m[1]))];
    let b = null;
    for (const id of ids.slice(0, 5)) {
      const x = (await (await fetch('/fr/api/v1/bookings/' + id, { headers: { Accept: 'application/json' } })).json()).data;
      if (String(x.reference) === String(ref)) { b = x; break; }
    }
    if (!b) return { ok: false, info: 'réservation introuvable dans Amenitiz' };
    if (lignes && lignes.length > 1) {
      // 28/12/2026 : plusieurs chambres dans la réservation : chacune sur sa ligne, d'abord celles du même type
      const brs = b.booked_rooms || [];
      if (brs.length !== lignes.length) return { ok: false, info: brs.length + ' chambres dans Amenitiz, ' + lignes.length + ' chez nous : laissé tel quel' };
      const propre = x => String(x || '').replace(/\s+/g, ' ').trim().toLowerCase();
      const reste = lignes.slice(), aFaire = [];
      const prendre = (br, va) => { const i = reste.findIndex(va); if (i < 0) return false; aFaire.push([br, reste.splice(i, 1)[0].chambre]); return true; };
      let libres = brs.filter(br => !prendre(br, l => l.chambre === String(br.individual_room_display)));
      libres = libres.filter(br => !prendre(br, l => propre(l.type) === propre(br.room_name)));
      libres.forEach(br => prendre(br, () => true));
      const faits = [];
      for (const [br, ch] of aFaire) {
        if (String(br.individual_room_display) === ch) continue;
        const c = await (await fetch('/fr/api/v1/booked_rooms/' + br.id + '/switch_candidates', { headers: { Accept: 'application/json' } })).json();
        let id = null;
        (function f(o) { if (id || !o || typeof o !== 'object') return; if (Array.isArray(o)) return o.forEach(f);
          if (o.id && String(o.number ?? o.name ?? o.label ?? o.display ?? '').trim() === ch) { id = o.id; return; } Object.values(o).forEach(f); })(c);
        if (!id) return { ok: false, info: 'ligne ' + ch + ' introuvable dans Amenitiz' };
        const q = await fetch('/fr/api/v1/calendar/booked_rooms/' + br.id + '/switch', { method: 'PUT',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-Token': jeton }, body: JSON.stringify({ individual_room_id: id }) });
        if (!q.ok) return { ok: false, info: 'Amenitiz a répondu ' + q.status + ' pour la ' + ch };
        faits.push((br.individual_room_display || 'aucune') + ' → ' + ch);
      }
      return { ok: true, info: faits.length ? 'lignes ' + faits.join(', ') : 'déjà sur les bonnes lignes' };
    }
    if ((b.booked_rooms || []).length !== 1) return { ok: false, info: 'plusieurs chambres dans la réservation : laissé tel quel' };
    const br = b.booked_rooms[0];
    if (String(br.individual_room_display) === String(chambre)) return { ok: true, info: 'déjà sur la ligne ' + chambre };
    const cands = await (await fetch('/fr/api/v1/booked_rooms/' + br.id + '/switch_candidates', { headers: { Accept: 'application/json' } })).json();
    const liste = JSON.stringify(cands);
    // on cherche {"id":X,...,"number"/"name":"148"} dans la reponse, quelle que soit sa forme
    let ir = null;
    (function f(o) { if (ir || !o || typeof o !== 'object') return; if (Array.isArray(o)) return o.forEach(f);
      const nom = String(o.number ?? o.name ?? o.label ?? o.display ?? '').trim();
      if (o.id && nom === String(chambre)) { ir = o.id; return; } Object.values(o).forEach(f); })(cands);
    if (!ir) return { ok: false, info: 'ligne ' + chambre + ' introuvable dans Amenitiz (' + liste.slice(0, 80) + ')' };
    const r = await fetch('/fr/api/v1/calendar/booked_rooms/' + br.id + '/switch', { method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-Token': jeton }, body: JSON.stringify({ individual_room_id: ir }) });
    if (!r.ok) return { ok: false, info: 'Amenitiz a répondu ' + r.status + ' ' + (await r.text()).slice(0, 120) };
    return { ok: true, info: 'ligne ' + (br.individual_room_display || 'aucune') + ' → ' + chambre };
  } catch (e) { return { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
}

async function robotLignes(SERVEUR, CLE) {
  if (robotLignesOccupe) return;
  robotLignesOccupe = true;
  try {
    const r = await fetch(SERVEUR + '/api/amz/jobs3?multi=1&cle=' + encodeURIComponent(CLE), { cache: 'no-store' });
    if (!r.ok) return;
    const jobs = (await r.json()).jobs || [];
    if (!jobs.length) return;
    const wid = await fenetreService();
    let tab = null;
    try {
      tab = await chrome.tabs.create({ windowId: wid, url: 'https://hotel-la-rocade.amenitiz.io/fr/admin/reservations', active: false });
      await waitLoaded(tab.id);
      for (const j of jobs) {
        let res;
        try { const out = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: amzLignePage, args: [j.ref, j.chambre, j.lignes || null] }); res = (out && out[0] && out[0].result) || { ok: false, info: 'pas de réponse de la page' }; }
        catch (e) { res = { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
        console.log('[Projet 2027] planning', j.qui, j.chambre, res);
        await fetch(SERVEUR + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify({ cle: CLE, action: j.cle, ok: res.ok, info: res.info }) });
      }
    } finally { if (tab) { try { await chrome.tabs.remove(tab.id); } catch (e) {} } }
  } catch (e) { console.log('[Projet 2027] planning : erreur', e); }
  finally { robotLignesOccupe = false; }
}


// ===== 10/12/2026 : chercher dans TOUTES les reservations Amenitiz (meme passees) un client 115 que le Coeur ne voit pas parmi les presents =====
let robotRechercheOccupe = false;
async function amzChercherPage(j) {
  try {
    if (!document.querySelector('meta[name="csrf-token"]') || /sign_in/.test(location.href)) return { ok: false, info: 'Chrome n\'est pas connecté à Amenitiz' };
    const mots = (j.nom || '').split(/[\s,-]+/).filter(m => m.length >= 3).sort((a, b) => b.length - a.length);
    if (!mots.length) return { ok: false, info: 'nom vide' };
    const deb = new Date(j.arrivee); deb.setDate(deb.getDate() - 2); const fin = new Date(j.depart); fin.setDate(fin.getDate() + 2);
    const iso = d => d.toISOString().slice(0, 10);
    const trouve = [], vus = new Set();
    for (const m of mots.slice(0, 2)) {
      const t = await (await fetch('/fr/admin/inject-reservations?' + new URLSearchParams({ 'search[search_term]': m }),
        { headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/javascript, */*' } })).text();
      for (const id of [...new Set([...t.matchAll(/booking_(\d+)/g)].map(x => x[1]))].slice(0, 20)) {
        if (vus.has(id)) continue; vus.add(id);
        const b = ((await (await fetch('/fr/api/v1/bookings/' + id, { headers: { Accept: 'application/json' } })).json()) || {}).data || {};
        if (b.status === 'cancelled') continue;
        if (b.arrival_date < iso(fin) && b.departure_date > iso(deb))
          trouve.push({ ref: b.reference, arrivee: b.arrival_date, depart: b.departure_date, statut: b.status, chambre: ((b.booked_rooms || [])[0] || {}).individual_room_display || '' });
      }
    }
    return { ok: true, trouve, info: trouve.length + ' réservation(s) trouvée(s)' };
  } catch (e) { return { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
}
async function robotRecherche(SERVEUR, CLE) {
  if (robotRechercheOccupe) return;
  robotRechercheOccupe = true;
  let tab = null;
  try {
    const r = await fetch(SERVEUR + '/api/amz/jobs4?cle=' + encodeURIComponent(CLE), { cache: 'no-store' });
    if (!r.ok) return;
    const jobs = (await r.json()).jobs || [];
    if (!jobs.length) return;
    const wid = await fenetreService();
    tab = await chrome.tabs.create({ windowId: wid, url: 'https://hotel-la-rocade.amenitiz.io/fr/admin/reservations', active: false });
    await waitLoaded(tab.id);
    for (const j of jobs) {
      let res;
      try { const out = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: amzChercherPage, args: [j] }); res = (out && out[0] && out[0].result) || { ok: false, info: 'pas de réponse de la page' }; }
      catch (e) { res = { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
      await fetch(SERVEUR + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify({ cle: CLE, action: j.cle, ok: res.ok, info: res.info, trouve: res.trouve || [] }) });
    }
  } catch (e) { console.log('[Projet 2027] recherche : erreur', e); }
  finally { if (tab) { try { await chrome.tabs.remove(tab.id); } catch (e) {} } robotRechercheOccupe = false; }
}

// ===== Lecture des boîtes Gmail ouvertes dans ce Chrome (Ivo, 12/12/2026) =====
// Sans aucun code : le flux Gmail des messages NON LUS de chaque compte connecté (titre, expéditeur, début du texte),
// lu avec la connexion de Chrome, toutes les 15 minutes, puis donné au Cœur qui trie et prévient Ivo. Lecture seule.
function decXml(x) { return String(x || '').replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&').trim(); }
async function lireGmail() {
  const cle = await lireCle(); if (!cle) return;
  const boites = [];
  for (let u = 0; u < 10; u++) {
    let t = '';
    try { const r = await fetch('https://mail.google.com/mail/u/' + u + '/feed/atom', { credentials: 'include', cache: 'no-store' }); if (!r.ok) break; t = await r.text(); } catch (e) { break; }
    const tete = t.split('<entry>')[0];
    const adr = ((tete.match(/[\w.+-]+@[\w-]+(\.[\w-]+)+/) || [])[0] || '').toLowerCase();
    if (!adr || boites.some(b => b.boite === adr)) break;  // au-delà du dernier compte, Gmail renvoie le compte 0
    const items = [...t.matchAll(/<entry>([\s\S]*?)<\/entry>/g)].map(m => {
      const e = m[1]; const g = re => decXml((e.match(re) || [])[1]);
      return { id: g(/<id>([\s\S]*?)<\/id>/), objet: g(/<title>([\s\S]*?)<\/title>/), resume: g(/<summary>([\s\S]*?)<\/summary>/),
               de_nom: g(/<author>[\s\S]*?<name>([\s\S]*?)<\/name>/), de: g(/<author>[\s\S]*?<email>([\s\S]*?)<\/email>/), date: g(/<issued>([\s\S]*?)<\/issued>/) };
    });
    boites.push({ boite: adr, items });
  }
  if (!boites.length) { console.log('[La Rocade] Gmail : aucune boîte lisible'); return; }
  try {
    await fetch(P27 + '/api/amz/gmail', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify({ cle, boites }) });
    console.log('[La Rocade] Gmail : ' + boites.map(b => b.boite + ' ' + b.items.length).join(', '));
  } catch (e) { console.log('[La Rocade] Gmail : Cœur injoignable'); }
}
chrome.alarms.create('gmail-coeur', { periodInMinutes: 15 });
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'gmail-coeur') lireGmail(); });
