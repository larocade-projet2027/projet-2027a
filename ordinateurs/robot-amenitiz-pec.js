// Projet 2027 - Robot Amenitiz : cree les reservations 115 / Departement / Prefecture lues dans les e-mails par le serveur.
// A inclure dans l'extension Chrome de l'ordinateur de Pamiers (connectee a Amenitiz), appele toutes les 30 secondes :
//   robotPec(SERVEUR, CLE_PONT)
// Regles (Ivo, 09/12/2026) :
//  - jamais de doublon : on cherche d'abord le nom dans Amenitiz ; s'il a deja une reservation qui couvre ces nuits, on ne cree rien ;
//  - chambre choisie par le serveur (jamais de bungalow), ecrite au debut du commentaire ;
//  - pas d'e-mail de confirmation envoye au client.
const AMZ_ROCADE = 'https://hotel-la-rocade.amenitiz.io';
let robotPecOccupe = false;

async function amzJeton() {
  const r = await fetch(AMZ_ROCADE + '/fr/admin/reservations', { credentials: 'include', cache: 'no-store' });
  const h = await r.text();
  const m = h.match(/<meta[^>]+name="csrf-token"[^>]+content="([^"]+)"/) || h.match(/<meta[^>]+content="([^"]+)"[^>]+name="csrf-token"/);
  if (!m) throw new Error('Chrome n\'est pas connecté à Amenitiz');
  return m[1];
}

async function amzJson(chemin, options) {
  const r = await fetch(AMZ_ROCADE + chemin, Object.assign({ credentials: 'include', cache: 'no-store', headers: { Accept: 'application/json' } }, options || {}));
  const t = await r.text();
  let j = null; try { j = JSON.parse(t); } catch (e) {}
  if (!r.ok) throw new Error('Amenitiz a répondu ' + r.status + ' ' + t.slice(0, 150));
  return j;
}

// Reservations deja dans Amenitiz pour ce nom (arrivee, depart, statut)
async function amzChercher(nom) {
  const r = await fetch(AMZ_ROCADE + '/fr/admin/inject-reservations?' + new URLSearchParams({ 'search[search_term]': nom }),
    { credentials: 'include', cache: 'no-store', headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/javascript, */*' } });
  const t = await r.text();
  const ids = [...new Set([...t.matchAll(/booking_(\d+)/g)].map(m => m[1]))].slice(0, 15);
  const out = [];
  for (const id of ids) {
    const s = JSON.stringify(await amzJson('/fr/api/v1/bookings/' + id));
    const a = (s.match(/"arrival_date":"([^"]+)"/) || [])[1], d = (s.match(/"departure_date":"([^"]+)"/) || [])[1];
    const st = (s.match(/"status":"([^"]+)"/) || [])[1];
    out.push({ id, arrivee: a, depart: d, statut: st });
  }
  return out;
}

async function amzCreer(j) {
  // 1. deja la ? (meme nom, sejour qui touche ces nuits, pas annule)
  const deja = (await amzChercher(j.nom)).filter(b => b.statut !== 'cancelled' && b.arrivee < j.depart && b.depart > j.arrivee);
  if (deja.length) return { ok: true, info: 'déjà dans Amenitiz (rien créé)' };
  // 2. une chambre libre dans Amenitiz pour ces dates (Supérieure d'abord)
  const dispo = await amzJson('/fr/api/v1/manual_bookings/v2/wizard/availability?' + new URLSearchParams({ arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: '1217', new_manual_booking: 'true' }));
  const types = Object.values(dispo.rooms || {}).filter(t => t.available > 0 && (t.individual_rooms || []).length);
  const pref = types.find(t => /Sup[ée]rieure/i.test(t.name) && !/PMR/i.test(t.name)) || types.find(t => !/Premium|PMR/i.test(t.name)) || types[0];
  if (!pref) return { ok: false, info: 'Amenitiz : aucune chambre disponible pour ces dates' };
  const ir = (pref.individual_rooms.find(x => String(x.number) === String(j.chambre)) || pref.individual_rooms[0]).id;
  // 3. creation (sans e-mail au client)
  const jeton = await amzJeton();
  const corps = { booking: { arrival_date: j.arrivee, departure_date: j.depart, rate_plan_id: 1217,
    client: { first_name: j.prenom || '-', last_name: j.nom, client_type: 'human' },
    rooms: [{ room_id: pref.id, individual_room_id: ir, arrival_date: j.arrivee, departure_date: j.depart,
      total_adult: Math.min(j.adultes || 1, pref.max_adults || 2), total_children: 0, children_ages: [], total_price_override: null, extras: [] }],
    email_dispatch: { confirmation: false, payment_link: false, sepa: false, confirmation_language: '' } }, new_manual_booking: true };
  const res = await amzJson('/fr/api/v1/manual_bookings/v2/bookings', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRF-Token': jeton }, body: JSON.stringify(corps) });
  // 4. commentaire (numero de chambre + 115 / Conseil Departemental / Prefecture)
  let id = res && (res.id || (res.data && res.data.id) || (res.booking && res.booking.id));
  if (!id) { const b = (await amzChercher(j.nom)).find(x => x.arrivee === j.arrivee && x.depart === j.depart); id = b && b.id; }
  if (id) {
    await fetch(AMZ_ROCADE + '/fr/api/v1/bookings/' + id + '/comments', { method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRF-Token': jeton }, body: JSON.stringify({ comment: j.commentaire }) });
  }
  return { ok: true, info: 'créé dans Amenitiz' + (id ? ' (n° ' + id + ')' : '') + ', chambre ' + (j.chambre || '?') };
}

async function robotPec(SERVEUR, CLE) {
  if (robotPecOccupe) return;
  robotPecOccupe = true;
  try {
    const r = await fetch(SERVEUR + '/api/amz/jobs2?cle=' + encodeURIComponent(CLE), { cache: 'no-store' });
    if (!r.ok) return;
    const jobs = (await r.json()).jobs || [];
    for (const j of jobs) {
      let res;
      try { res = await amzCreer(j); } catch (e) { res = { ok: false, info: String(e && e.message || e).slice(0, 200) }; }
      console.log('[Projet 2027] robot 115/Département', j.nom, res);
      await fetch(SERVEUR + '/api/amz/resultat', { method: 'POST', headers: { 'Content-Type': 'text/plain' },
        body: JSON.stringify({ cle: CLE, action: j.cle, ok: res.ok, info: res.info }) });
    }
  } catch (e) { console.log('[Projet 2027] robot 115/Département : erreur', e); }
  finally { robotPecOccupe = false; }
}
