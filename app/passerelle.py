# Projet 2027 - passerelle Channex (25/12/2026, choix d'Ivo) : prix, disponibilites et restrictions vers Booking, Expedia, Agoda... et reservations recues.
# Etape actuelle : espace d'essai Channex (staging) avec l'hotel d'essai demande pour la validation. Rien ne touche Amenitiz ni les vraies chambres.
# Regles Channex : changements regroupes en 1 appel, 10 appels/minute par hotel et par type, attendre Retry-After apres un 429,
# envoi complet (500 jours) 1 fois par 24 h au plus, reservations lues dans booking_revisions/feed puis confirmees (ack) APRES les avoir gardees.
# Jamais de carte bancaire gardee (champ guarantee jete). Cle : Reglages, jamais dans ce depot.
import copy, html, json, os, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import date, timedelta
DOSSIER = "/data/passerelle"
URL = "https://staging.channex.io/api/v1"
JOURS = 500; ATTENTE = 45; ECART = 7
V = threading.RLock(); ENVOI = threading.Lock(); DERNIER = {}
CHAMPS = {"prix": "rate", "min": "min_stay_arrival", "max": "max_stay", "ferme": "stop_sell", "pas_arrivee": "closed_to_arrival", "pas_depart": "closed_to_departure"}
NOMS = {"prix": "Prix", "min": "Séjour minimum", "max": "Séjour maximum", "ferme": "Vente fermée", "pas_arrivee": "Pas d'arrivée", "pas_depart": "Pas de départ", "dispo": "Chambres libres"}
ESSAI = {"nom": "Test Property - Projet 2027", "monnaie": "USD", "cx": "",
         "chambres": [{"id": "twin", "nom": "Twin Room", "pers": 2, "stock": 8, "cx": ""}, {"id": "double", "nom": "Double Room", "pers": 2, "stock": 6, "cx": ""}],
         "tarifs": [{"id": "twin-bar", "nom": "Best Available Rate", "chambre": "twin", "base": 100, "cx": ""}, {"id": "twin-bb", "nom": "Bed & Breakfast", "chambre": "twin", "base": 120, "cx": ""},
                    {"id": "double-bar", "nom": "Best Available Rate", "chambre": "double", "base": 100, "cx": ""}, {"id": "double-bb", "nom": "Bed & Breakfast", "chambre": "double", "base": 120, "cx": ""}],
         "jours": {}, "dispo": {}, "attente": {}, "modifie": 0, "journal": [], "complet": 0, "vues": {}}

def f(n): return os.path.join(DOSSIER, n)
def lire(n, d):
    try:
        with open(f(n)) as h: return json.load(h)
    except Exception: return copy.deepcopy(d)
def ecrire(n, v):
    os.makedirs(DOSSIER, exist_ok=True); t = f(n) + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.replace(t, f(n))
def plan(): return lire("plan.json", ESSAI)
def iso(d): return d.isoformat()

def defaut(t, j):
    d = date.fromisoformat(j)  # prix de base : + 15 le vendredi et le samedi, + 20 de mi-juin a mi-septembre
    return {"prix": t["base"] + (15 if d.weekday() in (4, 5) else 0) + (20 if (6, 15) <= (d.month, d.day) <= (9, 14) else 0), "min": 1, "max": 0, "ferme": False, "pas_arrivee": False, "pas_depart": False}
def valeur(p, t, j): return {**defaut(t, j), **p["jours"].get(t["id"], {}).get(j, {})}
def libres(p, c, j): return p["dispo"].get(c["id"], {}).get(j, c["stock"])

def changer(p, cible, du, au, champs):
    """Un changement fait dans la page (tarif ou chambre). Seul ce qui change vraiment est note pour l'envoi."""
    d, fin = date.fromisoformat(du), date.fromisoformat(au)
    if d < date.today(): raise ValueError("La date est déjà passée")
    if fin < d or (fin - d).days >= JOURS * 2: raise ValueError("Les dates ne vont pas")
    t = next((x for x in p["tarifs"] if x["id"] == cible), None); c = next((x for x in p["chambres"] if x["id"] == cible), None); n = 0
    if not t and not c: raise ValueError("Tarif inconnu")
    while d <= fin:
        j = iso(d)
        if c:
            v = int(champs["dispo"])
            if not 0 <= v <= 500: raise ValueError("Nombre de chambres impossible")
            if v != libres(p, c, j): p["dispo"].setdefault(c["id"], {})[j] = v; p["attente"][f"d|{c['id']}|{j}"] = {"dispo": v}; n += 1
        else:
            avant = valeur(p, t, j); nouv = {k: v for k, v in champs.items() if avant[k] != v}
            if nouv:
                p["jours"].setdefault(t["id"], {}).setdefault(j, {}).update(nouv); p["attente"].setdefault(f"t|{t['id']}|{j}", {}).update(champs); n += 1
        d += timedelta(1)
    if n: p["modifie"] = time.time()
    return n

def grouper(p, attente):
    """Jours qui se suivent avec les memes valeurs -> une seule ligne date_from / date_to."""
    out = {"d": [], "t": []}; ids = {x["id"]: x["cx"] for x in p["chambres"] + p["tarifs"]}; prec = {}
    for cle in sorted(attente):
        g, i, j = cle.split("|")
        if j < iso(date.today()): continue
        v = attente[cle]; der = prec.get((g, i))
        if der and der["_v"] == v and iso(date.fromisoformat(der["date_to"]) + timedelta(1)) == j: der["date_to"] = j; continue
        l = {"property_id": p["cx"], ("room_type_id" if g == "d" else "rate_plan_id"): ids[i], "date_from": j, "date_to": j, "_v": v}
        for k, x in v.items():
            l["availability" if k == "dispo" else CHAMPS[k]] = f"{x:.2f}" if k == "prix" else x
        out[g].append(l); prec[(g, i)] = l
    return {g: [{k: x for k, x in l.items() if k != "_v"} for l in ls] for g, ls in out.items()}

def appel(cle, m, chemin, corps=None):
    """Un appel Channex : jamais plus vite que la limite, attend Retry-After, 3 essais."""
    limite = chemin in ("/availability", "/restrictions") and m == "POST"
    for essai in range(3):
        if limite:
            a = DERNIER.get(chemin, 0) + ECART - time.time()
            if a > 0: time.sleep(a)
            DERNIER[chemin] = time.time()
        r = urllib.request.Request(URL + chemin, method=m, data=json.dumps(corps).encode() if corps is not None else None,
                                   headers={"user-api-key": cle, "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Projet2027"})
        try:
            with urllib.request.urlopen(r, timeout=60) as h: return json.loads(h.read() or b"{}")
        except urllib.error.HTTPError as x:
            if (x.code == 429 or x.code >= 500) and essai < 2:
                try: s = int(x.headers.get("Retry-After") or 0)
                except ValueError: s = 0
                time.sleep(min(max(s, 10 if x.code == 429 else 3), 90)); continue
            if x.code == 401: raise RuntimeError("clé Channex refusée")
            raise RuntimeError(f"Channex {x.code} : {x.read()[:200].decode('utf-8', 'replace')}")
        except (urllib.error.URLError, TimeoutError) as x:
            if essai == 2: raise RuntimeError(f"Channex ne répond pas ({type(x).__name__})")
            time.sleep(3)

def note(p, quoi, taches, nb, alertes=()):
    p["journal"] = ([{"quand": time.strftime("%d/%m %H:%M:%S"), "quoi": quoi, "taches": taches, "lignes": nb, "alertes": [str(a)[:200] for a in alertes][:5]}] + p["journal"])[:150]

def envoyer(cle, complet=False):
    """Envoie ce qui attend : 1 appel pour les chambres, 1 pour les prix et restrictions. Ce qui rate reste en attente."""
    with ENVOI:
        with V: p = plan(); att = copy.deepcopy(p["attente"])
        if not p["cx"]: raise RuntimeError("L'hôtel d'essai n'est pas encore créé")
        if complet:
            if time.time() - p["complet"] < 86400: raise RuntimeError("Envoi complet déjà fait il y a moins de 24 h")
            js = [iso(date.today() + timedelta(i)) for i in range(JOURS)]
            tout = {f"d|{c['id']}|{j}": {"dispo": libres(p, c, j)} for c in p["chambres"] for j in js}
            tout.update({f"t|{t['id']}|{j}": valeur(p, t, j) for t in p["tarifs"] for j in js}); att = {**att, **tout}
        lots = grouper(p, att); n = 0
        for g, chemin, nom in (("d", "/availability", "Chambres libres"), ("t", "/restrictions", "Prix et restrictions")):
            cles = [k for k in att if k.startswith(g + "|")]
            if lots[g]:
                r = appel(cle, "POST", chemin, {"values": lots[g]}); n += 1
                with V:
                    p = plan(); note(p, ("Envoi complet : " if complet else "") + nom, [x.get("id") for x in r.get("data") or []], len(lots[g]), (r.get("meta") or {}).get("warnings") or [])
                    for k in cles:
                        if p["attente"].get(k) == att[k] or (complet and k in p["attente"] and all(att[k].get(a) == b for a, b in p["attente"][k].items())): p["attente"].pop(k)
                    ecrire("plan.json", p)
            elif cles:
                with V:
                    p = plan(); [p["attente"].pop(k, None) for k in cles]; ecrire("plan.json", p)
        if complet:
            with V: p = plan(); p["complet"] = time.time(); ecrire("plan.json", p)
        return n

def creer_hotel(cle):
    """Cree l'hotel d'essai, ses 2 chambres et ses 4 tarifs. Reprend ou il s'est arrete, jamais deux fois."""
    with ENVOI:
        p = plan()
        def garder(objet, chemin, corps):
            if objet["cx"]: return
            objet["cx"] = appel(cle, "POST", chemin, corps)["data"]["id"]
            with V: q = plan(); q.update({k: p[k] for k in ("cx", "chambres", "tarifs")}); ecrire("plan.json", q)
        garder(p, "/properties", {"property": {"title": p["nom"], "currency": p["monnaie"], "property_type": "hotel", "timezone": "Europe/Paris", "country": "FR", "settings": {"min_stay_type": "arrival"}}})
        for c in p["chambres"]: garder(c, "/room_types", {"room_type": {"property_id": p["cx"], "title": c["nom"], "count_of_rooms": c["stock"], "occ_adults": c["pers"], "occ_children": 0, "occ_infants": 0, "default_occupancy": c["pers"]}})
        cid = {c["id"]: c for c in p["chambres"]}
        for t in p["tarifs"]: garder(t, "/rate_plans", {"rate_plan": {"title": t["nom"], "property_id": p["cx"], "room_type_id": cid[t["chambre"]]["cx"], "options": [{"occupancy": cid[t["chambre"]]["pers"], "is_primary": True}]}})

def nuits(res, p):
    ids = {c["cx"]: c["id"] for c in p["chambres"]}; out = {}
    if res.get("status") == "cancelled": return out
    for r in res.get("rooms") or []:
        c = ids.get(r.get("room_type_id"))
        if not c: continue
        d, fin = date.fromisoformat(r["checkin_date"]), date.fromisoformat(r["checkout_date"])
        while d < fin: out[(c, iso(d))] = out.get((c, iso(d)), 0) + 1; d += timedelta(1)
    return out

def recevoir(cle):
    """Nouvelles reservations, changements, annulations : gardees, chambres recomptees, puis confirmees a Channex."""
    p = plan(); n = 0
    if not p["cx"]: return 0
    r = appel(cle, "GET", "/booking_revisions/feed?" + urllib.parse.urlencode({"filter[property_id]": p["cx"], "order[inserted_at]": "asc", "pagination[limit]": 100}))
    for x in r.get("data") or []:
        a = {k: v for k, v in (x.get("attributes") or {}).items() if k != "guarantee"}; rid = x["id"]; bid = a.get("booking_id") or rid
        with V:
            p = plan(); tout = lire("reservations.json", {})
            if rid not in p["vues"]:
                avant = nuits(tout[bid], p) if bid in tout else {}; apres = nuits(a, p); ch = {c["id"]: c for c in p["chambres"]}
                for (c, j) in set(avant) | set(apres):
                    e = avant.get((c, j), 0) - apres.get((c, j), 0)
                    if e and j >= iso(date.today()):
                        v = max(0, libres(p, ch[c], j) + e); p["dispo"].setdefault(c, {})[j] = v; p["attente"][f"d|{c}|{j}"] = {"dispo": v}; p["modifie"] = time.time()
                tout[bid] = a; ecrire("reservations.json", tout)
                p["vues"][rid] = int(time.time()); p["vues"] = dict(sorted(p["vues"].items(), key=lambda z: z[1])[-3000:])
                note(p, {"new": "Réservation reçue", "modified": "Réservation changée", "cancelled": "Réservation annulée"}.get(a.get("status"), "Réservation"), [rid], 1); ecrire("plan.json", p)
        appel(cle, "POST", f"/booking_revisions/{rid}/ack", {}); n += 1
    return n

ETAT = {}
def tour(cle):
    p = plan()
    if not p["cx"]: return
    if p["attente"] and time.time() - p["modifie"] >= ATTENTE: envoyer(cle)
    if time.time() - ETAT.get("_lu", 0) >= 60: recevoir(cle); ETAT["_lu"] = time.time()
    if p["complet"] and time.localtime().tm_hour == 3 and time.time() - p["complet"] > 86400: envoyer(cle, True)

def boucle(reglages):
    pause = 10
    while True:
        try:
            cle = (reglages().get("channex_cle") or "").strip()
            if cle: tour(cle); ETAT.update(ok=True, erreur=""); pause = 10
        except Exception as x: ETAT.update(ok=False, erreur=str(x)[:160], erreur_quand=time.strftime("%d/%m %H:%M")); pause = min(pause * 2, 600)
        time.sleep(pause)

def etat(r):
    p = plan()
    return {"cle": bool(r.get("channex_cle")), "hotel_essai": bool(p["cx"]) and all(x["cx"] for x in p["chambres"] + p["tarifs"]), "en_attente": len(p["attente"]), "envois": len(p["journal"]),
            "reservations": len(lire("reservations.json", {})), "ok": ETAT.get("ok"), "erreur": ETAT.get("erreur"), "erreur_quand": ETAT.get("erreur_quand")}

def action(fm, r):
    """Boutons de la page /tarifs. Renvoie le message a afficher."""
    cle = (r.get("channex_cle") or "").strip(); quoi = fm.get("quoi")
    if quoi == "changer":
        champs = {}
        for k in ("prix", "min", "max", "dispo"):
            if (fm.get(k) or "").strip(): champs[k] = round(float(fm[k].replace(",", ".")), 2) if k == "prix" else int(fm[k])
        for k in ("ferme", "pas_arrivee", "pas_depart"):
            if fm.get(k) in ("oui", "non"): champs[k] = fm[k] == "oui"
        if champs.get("prix", 1) <= 0 or champs.get("min", 1) < 1 or champs.get("max", 0) < 0: raise ValueError("Le prix ou le séjour ne va pas")
        with V:
            p = plan(); chambre = fm.get("cible") in [c["id"] for c in p["chambres"]]
            champs = {k: v for k, v in champs.items() if (k == "dispo") == chambre}
            if not champs: raise ValueError("Pour une chambre, remplissez « Chambres libres ». Pour un tarif, le prix ou les règles.")
            n = changer(p, fm.get("cible"), fm.get("du") or "", fm.get("au") or fm.get("du") or "", champs); ecrire("plan.json", p)
        return f"{n} jour(s) changé(s). Tout part ensemble dans {ATTENTE} secondes, ou avec le bouton « Envoyer maintenant »." if n else "Rien à changer : c'était déjà comme ça."
    if not cle: raise ValueError("La clé Channex n'est pas encore dans les Réglages")
    if quoi == "creer": creer_hotel(cle); return "Hôtel d'essai créé chez Channex."
    if quoi == "envoyer": return f"Envoyé en {envoyer(cle)} appel(s)."
    if quoi == "complet": return f"Envoi complet de {JOURS} jours fait en {envoyer(cle, True)} appels."
    if quoi == "lire": return f"{recevoir(cle)} réservation(s) reçue(s)."
    raise ValueError("Bouton inconnu")

def page(r, q, message=""):
    e = lambda x: html.escape(str(x), quote=True); p = plan(); h = iso(date.today())
    try: debut = max(date.today(), date.fromisoformat(q.get("du") or h))
    except ValueError: debut = date.today()
    js = [iso(debut + timedelta(i)) for i in range(14)]; et = etat(r)
    cel = lambda t, v: "—" if v["ferme"] else f"{v['prix']:g}" + (f"<br><small>min {v['min']}</small>" if v["min"] > 1 else "") + (f"<br><small>max {v['max']}</small>" if v["max"] else "") + ("<br><small>pas d'arrivée</small>" if v["pas_arrivee"] else "") + ("<br><small>pas de départ</small>" if v["pas_depart"] else "")
    lignes = ""
    for c in p["chambres"]:
        lignes += f"<tr class=c><th>{e(c['nom'])}<br><small>chambres libres</small></th>" + "".join(f"<td>{libres(p, c, j)}</td>" for j in js) + "</tr>"
        for t in p["tarifs"]:
            if t["chambre"] == c["id"]: lignes += f"<tr><th>{e(t['nom'])}</th>" + "".join(f"<td>{cel(t, valeur(p, t, j))}</td>" for j in js) + "</tr>"
    noms = {c["id"]: c["nom"] for c in p["chambres"]}
    choix = "".join(f"<option value={t['id']}>{e(noms[t['chambre']])} – {e(t['nom'])}</option>" for t in p["tarifs"]) + "".join(f"<option value={c['id']}>{e(c['nom'])} – chambres libres</option>" for c in p["chambres"])
    ouinon = lambda k: f"<label>{NOMS[k]}<select name={k}><option value=''>ne pas changer<option value=oui>oui<option value=non>non</select></label>"
    bouton = lambda k, t: f"<form method=post><input type=hidden name=quoi value={k}><button class=gros>{t}</button></form>"
    jl = "".join(f"<tr><td>{e(x['quand'])}</td><td>{e(x['quoi'])}{' ⚠️ ' + e('; '.join(x['alertes'])) if x['alertes'] else ''}</td><td style='word-break:break-all'><small>{e(', '.join(str(z) for z in x['taches']))}</small></td></tr>" for x in p["journal"][:40]) or "<tr><td colspan=3>Aucun envoi pour l'instant.</td></tr>"
    msg = f"<div class=carte><b>{e(message)}</b></div>" if message else ""
    sit = "✅ Relié à Channex (espace d'essai)" if et["cle"] and et["hotel_essai"] else ("Clé enregistrée. Il reste à créer l'hôtel d'essai." if et["cle"] else "Pas encore relié : il manque la clé Channex dans les Réglages.")
    return f"""<style>.g{{overflow-x:auto}}.g table{{border-collapse:collapse}}.g td,.g th{{border:1px solid #cbd3dc;padding:7px;text-align:center;min-width:58px;font-size:15px}}.g th{{text-align:left;min-width:140px}}.g .c{{background:#dcebfb}}.f{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}.f label{{margin:0}}.f input,.f select{{width:100%}}</style>
{msg}<div class=carte><b>{sit}</b>{'<p>⚠️ ' + e(et['erreur']) + '</p>' if et['erreur'] else ''}<p>Hôtel d'essai seulement : vos vraies chambres et Amenitiz ne sont pas touchés. En attente d'envoi : {et['en_attente']} jour(s).</p></div>
<div class=carte><h2>Changer un prix ou une disponibilité</h2><form method=post><input type=hidden name=quoi value=changer><div class=f><label>Quoi<select name=cible>{choix}</select></label><label>Du<input type=date name=du min={h} value={js[0]} required></label><label>Au (compris)<input type=date name=au min={h} value={js[0]}></label>
<label>Prix ({e(p['monnaie'])})<input name=prix inputmode=decimal></label><label>Séjour minimum<input name=min inputmode=numeric></label><label>Séjour maximum<input name=max inputmode=numeric></label><label>Chambres libres<input name=dispo inputmode=numeric></label>{ouinon('ferme')}{ouinon('pas_arrivee')}{ouinon('pas_depart')}</div><button class="gros vert">Enregistrer</button></form>{bouton('envoyer', 'Envoyer maintenant') if et['hotel_essai'] else ''}</div>
<div class=carte><h2>Planning des prix</h2><form method=get><label>À partir du <input type=date name=du min={h} value={js[0]}></label><button>Afficher</button></form><div class=g><table><tr><th></th>{''.join(f'<th style="min-width:58px">{j[8:]}/{j[5:7]}</th>' for j in js)}</tr>{lignes}</table></div></div>
<div class=carte><h2>Channex</h2>{bouton('creer', "Créer l'hôtel d'essai") if et['cle'] and not et['hotel_essai'] else ''}{bouton('complet', 'Envoi complet (500 jours)') + bouton('lire', 'Lire les réservations') if et['hotel_essai'] else ''}<div class=g><table><tr><th>Quand</th><th>Quoi</th><th>Numéros pour la validation</th></tr>{jl}</table></div></div>"""
