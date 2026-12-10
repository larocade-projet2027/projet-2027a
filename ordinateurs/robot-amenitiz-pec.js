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
    const ids = [...new Set([...t.matchAll(/booking_(\d+)/g)].map(m => m[1]))].slice(0, 15);
    for (const id of ids) {
      const b = (await json('/fr/api/v1/bookings/' + id)).data || {};
      if (b.status !== 'cancelled' && b.arrival_date < j.depart && b.departure_date > j.arrivee) return { ok: true, info: 'déjà dans Amenitiz (rien créé, réf. ' + b.reference + ')' };
    }
    // 2. une chambre libre : celle choisie par le serveur, sinon une Superieure
    const dispo = await json('/fr/api/v1/manual_bookings/v2/wizard/availability?' + new URLSearchParams({ arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: '1217', new_manual_booking: 'true' }));
    const types = Object.values(dispo.rooms || {}).filter(x => x.available > 0 && (x.individual_rooms || []).length);
    const exact = types.find(x => x.individual_rooms.some(r => String(r.number) === String(j.chambre)));
    const pref = exact || types.find(x => /Sup[ée]rieure/i.test(x.name) && !/PMR/i.test(x.name)) || types.find(x => !/Premium|PMR/i.test(x.name));
    if (!pref) return { ok: false, info: 'Amenitiz : aucune chambre disponible pour ces dates' };
    const ir = (pref.individual_rooms.find(r => String(r.number) === String(j.chambre)) || pref.individual_rooms[0]);
    // 3. creation (sans e-mail au client)
    const corps = { booking: { arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: 1217,
      client: { first_name: j.prenom || '-', last_name: j.nom + ' ' + (j.organisme === 'CD' ? 'Conseil Départemental' : j.organisme === 'PREF' ? 'Préfecture' : '115'), client_type: 'human' },
      rooms: [{ room_id: pref.id, individual_room_id: ir.id, arrival_date: j.arrivee, departure_date: j.depart,
        total_adult: Math.min(j.adultes || 1, pref.max_adults || 2), total_children: 0, children_ages: [], total_price_override: null, extras: [] }],
      email_dispatch: { confirmation: false, payment_link: false, sepa: false, confirmation_language: '' } }, new_manual_booking: true };
    const res = await json('/fr/api/v1/manual_bookings/v2/bookings', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRF-Token': meta.content }, body: JSON.stringify(corps) });
    return { ok: true, ref: String(res.booking_uuid || ''), chambre: String(ir.number), info: 'créé dans Amenitiz (réf. ' + (res.booking_uuid || res.booking_id) + '), ligne ' + ir.number };
  } catch (e) { return { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
}

async function robotPec(SERVEUR, CLE) {
  if (robotPecOccupe) return;
  robotPecOccupe = true;
  try {
    const r = await fetch(SERVEUR + '/api/amz/jobs2?cle=' + encodeURIComponent(CLE), { cache: 'no-store' });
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
        try { await fetch('http://localhost:8767/api/commentaire?hotel=rocade', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: res.ref, texte: j.commentaire }) }); } catch (e) {}
      }
      console.log('[Projet 2027] robot 115/Département', j.nom, res);
      await fetch(SERVEUR + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' },
        body: JSON.stringify({ cle: CLE, action: j.cle, ok: res.ok, info: res.info }) });
    }
  } catch (e) { console.log('[Projet 2027] robot 115/Département : erreur', e); }
  finally { robotPecOccupe = false; }
}
