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
    const pref = exact || ok[0];
    if (!pref) return { ok: false, info: 'Amenitiz : aucune chambre disponible pour ces dates' };
    const ir = (pref.individual_rooms.find(r => String(r.number) === String(j.chambre)) || pref.individual_rooms.find(r => !bungalow(r) && !pourClients(r)));
    // 3. creation (sans e-mail au client)
    const corps = { booking: { arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: 1217,
      client: { first_name: j.prenom || '-', last_name: j.nom + ' ' + (j.organisme === 'CD' ? 'Conseil Départemental' : j.organisme === 'PREF' ? 'Préfecture' : j.organisme === 'AGODA' ? 'Agoda' : '115'), client_type: 'human' },
      rooms: [{ room_id: pref.id, individual_room_id: ir.id, arrival_date: j.arrivee, departure_date: j.depart,
        total_adult: Math.min(j.adultes || 1, pref.max_adults || 2), total_children: 0, children_ages: [], total_price_override: (j.organisme === 'AGODA' && j.prix) ? Number(j.prix) : null, extras: [] }],
      email_dispatch: { confirmation: false, payment_link: false, sepa: false, confirmation_language: '' } }, new_manual_booking: true };
    // 20/12/2026 : Agoda = prix paye par Agoda (si Amenitiz refuse ce prix, on recree au prix normal)
    const envoyer = () => json('/fr/api/v1/manual_bookings/v2/bookings', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRF-Token': meta.content }, body: JSON.stringify(corps) });
    let res;
    try { res = await envoyer(); }
    catch (e) { if (corps.booking.rooms[0].total_price_override == null) throw e; corps.booking.rooms[0].total_price_override = null; res = await envoyer(); }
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
        // le numero au debut du commentaire = la chambre vraiment donnee par Amenitiz (14/12/2026)
        const com = res.chambre ? String(j.commentaire || '').replace(/^\s*(\d{3}|\?)/, res.chambre) : j.commentaire;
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
async function amzLignePage(ref, chambre) {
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
    const r = await fetch(SERVEUR + '/api/amz/jobs3?cle=' + encodeURIComponent(CLE), { cache: 'no-store' });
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
        try { const out = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: amzLignePage, args: [j.ref, j.chambre] }); res = (out && out[0] && out[0].result) || { ok: false, info: 'pas de réponse de la page' }; }
        catch (e) { res = { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
        console.log('[Projet 2027] planning', j.qui, j.chambre, res);
        await fetch(SERVEUR + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify({ cle: CLE, action: j.cle, ok: res.ok, info: res.info }) });
      }
    } finally { if (tab) { try { await chrome.tabs.remove(tab.id); } catch (e) {} } }
  } catch (e) { console.log('[Projet 2027] planning : erreur', e); }
  finally { robotLignesOccupe = false; }
}
