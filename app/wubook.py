# Projet 2027 - passerelle WuBook / WooDoo (Ivo, 01/01/2027 : « je prefere commencer par WuBook ») vers Booking, Expedia, Agoda.
# API « Wired » (XML-RPC), documentation https://tdocs.wubook.net/wired.html : aucune certification, jeton permanent + numero d'hotel (lcode).
# ETAPES, toujours dans cet ordre, rien d'automatique vers les clients sans Ivo :
#   1. relier    : Ivo colle le jeton et le numero d'hotel sur /wubook ; le Coeur LIT seulement ;
#   2. preparer  : bouton d'Ivo -> 6 types de chambre et 3 grilles de prix (Booking, Expedia, Agoda) crees dans WuBook ;
#   3. essai     : chambres libres et prix envoyes a WuBook TANT QU'AUCUN site n'y est branche (personne ne peut reserver) ;
#   4. ouvert    : bouton d'Ivo seulement : le Coeur envoie aussi quand des sites sont branches.
# GARDE-FOU : La Rocade est deja dans WuBook par Amenitiz (Agoda). Si un site est branche et que l'etape 4 n'est pas ouverte, le Coeur n'ecrit RIEN.
# Limites WuBook : peu d'appels, changements regroupes (5 min), une lecture des reservations toutes les 2 h en plus des avis recus.
# Reservations gardees AVANT d'etre marquees lues. Jamais de carte bancaire gardee. Donnees clients : /data/wubook, jamais dans ce depot ni dans /sante.
import copy, html, json, math, os, secrets, socket, threading, time, xmlrpc.client
from datetime import date, datetime, timedelta
import vente
DOSSIER = "/data/wubook"
URL = "https://wired.wubook.net/xrws/"      # la barre finale compte
RETOUR = "https://200-234-73-222.sslip.io/api/wubook/avis"
JOURS, LOT = 365, 300                        # un an de ventes ; changements regroupes 5 minutes
V = threading.RLock(); TRAVAIL = threading.Lock(); ETAT = {}; AVIS = []
COURTS = {"sup": ("SUP", 2), "premium": ("PREM", 2), "pmr": ("PMR", 2), "triple": ("TRI", 3), "fam4": ("FAM4", 4), "fam5": ("FAM5", 5)}
class Refus(Exception): pass

# ---------- Fichiers (lisibles par le serveur seul) ----------
def _f(n): return os.path.join(DOSSIER, n)
def lire(n, d):
    try:
        with open(_f(n)) as h: return json.load(h)
    except FileNotFoundError: return copy.deepcopy(d)
def ecrire(n, v):
    os.makedirs(DOSSIER, exist_ok=True); t = _f(n) + ".tmp"
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as h: json.dump(v, h, ensure_ascii=False); h.flush(); os.fsync(h.fileno())
    os.replace(t, _f(n))
def reglage(**k):
    with V:
        g = lire("reglage.json", {})
        if k: g.update(k); ecrire("reglage.json", g)
        return g

# ---------- Appels ----------
class _Transport(xmlrpc.client.SafeTransport):
    def make_connection(self, h): c = super().make_connection(h); c.timeout = 60; return c
def serveur(): return xmlrpc.client.ServerProxy(URL, transport=_Transport(), allow_none=True)
def appel(nom, *a, sans_hotel=False):
    """WuBook repond [code, resultat] ; code 0 = bon. Le jeton n'apparait jamais dans une erreur."""
    g = reglage()
    if not g.get("jeton") or not (g.get("lcode") or sans_hotel): raise Refus("WuBook n'est pas encore relié")
    try: r = getattr(serveur(), nom)(g["jeton"], *([] if sans_hotel else [int(g["lcode"])]), *a)
    except xmlrpc.client.ProtocolError as x: raise Refus(f"WuBook a répondu par une erreur ({x.errcode})") from None
    except xmlrpc.client.Fault as x: raise Refus(f"WuBook refuse la demande « {nom} » (n° {x.faultCode})") from None
    except (OSError, socket.timeout, xmlrpc.client.Error, ValueError): raise Refus("WuBook ne répond pas") from None
    if not isinstance(r, (list, tuple)) or len(r) < 2: raise Refus("Réponse de WuBook inattendue")
    if r[0] != 0: raise Refus(f"WuBook : {str(r[1]).replace(g['jeton'], '…')[:140]} (n° {r[0]})")
    return r[1]

# ---------- Etape 1 : relier (lecture seule) ----------
def relier(jeton, lcode):
    jeton, lcode = (jeton or "").strip(), (lcode or "").strip()
    if not jeton or any(c.isspace() for c in jeton) or not 6 <= len(jeton) <= 300: raise Refus("Le jeton n'est pas complet. Recopiez-le dans WuBook et recommencez")
    if not lcode.isdigit() or len(lcode) > 12: raise Refus("Le numéro d'hôtel (Hotel ID) contient seulement des chiffres")
    avant = reglage(); reglage(jeton=jeton, lcode=lcode)
    try: controler()
    except Refus:
        with V: ecrire("reglage.json", avant)
        raise
    if avant.get("lcode") not in (None, lcode): reglage(chambres={}, grilles={}, ouvert=False); ecrire("envoye.json", {})   # autre hotel : on repart de zero
    return "✅ WuBook est relié. Rien n'a été changé chez eux."
def controler():
    """Lecture seule : chambres, grilles de prix, sites branches."""
    ch = appel("fetch_rooms"); gr = appel("get_pricing_plans"); ot = appel("get_otas")
    sites = [str(o.get("tag") or o.get("ctype") or o.get("id") or "?")[:30] for o in ot if isinstance(o, dict)] if isinstance(ot, list) else [str(k)[:30] for k in (ot or {})]
    ETAT.update(controle=time.strftime("%d/%m %H:%M"), chambres=len(ch), grilles=len(gr), sites=sites, erreur=""); return ch, gr, sites
def peut_ecrire():
    """Jamais d'ecriture a l'aveugle : les sites branches sont relus juste avant."""
    _, _, sites = controler()
    if sites and not reglage().get("ouvert"): raise Refus("Des sites sont déjà branchés sur ce compte WuBook : le Cœur n'écrit rien tant que vous n'ouvrez pas l'envoi")

# ---------- Etape 2 : chambres et grilles de prix ----------
def preparer():
    """Cree ce qui manque, reprend ou il s'est arrete, jamais deux fois (retrouve par nom court / nom)."""
    with TRAVAIL:
        peut_ecrire(); ch, gr, _ = controler(); g = reglage(); chambres, grilles = dict(g.get("chambres") or {}), dict(g.get("grilles") or {}); n = 0
        la = {str(c.get("shortname")): c["id"] for c in ch if not c.get("subroom")}; lg = {str(p.get("name")): p["id"] for p in gr}
        for t, nom, hiver, _, nums in vente.TYPES:
            court, pers = COURTS[t]
            if court not in la: la[court] = appel("new_room", 1, nom, pers, hiver, 0, court, "nb"); n += 1   # 0 chambre libre par defaut : rien n'est vendable avant l'envoi
            chambres[t] = la[court]; reglage(chambres=chambres)
        for s in vente.SITES:
            if "Coeur " + s not in lg: lg["Coeur " + s] = appel("add_pricing_plan", "Coeur " + s); n += 1
            grilles[s] = lg["Coeur " + s]; reglage(grilles=grilles)
    return f"✅ WuBook est prêt : 6 types de chambre et 3 grilles de prix ({n} créé(s))."

# ---------- Etape 3 : chambres libres et prix ----------
def actives(): return [x for x in lire("resas.json", {}).values() if x.get("etat") == "active" and not x.get("integree")]
def voulu(maint=None):
    """Ce que WuBook doit afficher pour 365 jours : {"d": {type: [libres]}, site: {type: [prix]}}. None si l'occupation n'est pas connue."""
    import vente_directe as VD
    a = (maint or datetime.now()).date(); js = [a + timedelta(i) for i in range(JOURS)]; v = vente.lire()
    if vente.occupees(a) is None: return None
    with open(vente.OCCUPATION) as h: occ = [(int(n), x, y) for n, x, y in json.load(h)]
    occ += [(b["n"], b["du"], b["au"]) for b in VD.blocages()]   # chambres en cours de paiement sur notre site
    recues = actives(); ids = {str(i): t for t, i in (reglage().get("chambres") or {}).items()}; out = {"d": {t: [] for t in vente.NOMS}, **{s: {t: [] for t in vente.NOMS} for s in vente.SITES}}
    for j in js:
        k = j.isoformat(); pris = {n for n, x, y in occ if x <= k < y}; sans = VD.sans_numero([j])
        for t in vente.NOMS:
            vendues = sum(1 for r in recues if r["du"] <= k < r["au"] for c in r["rooms"] if ids.get(str(c)) == t)   # recues de WuBook, pas encore sur notre page
            out["d"][t].append(max(0, vente.libres(v, t, j, pris) - sans.get(t, 0) - sans.get("?", 0) - vendues)); p = vente.prix(v, t, j)
            for s in vente.SITES: out[s][t].append(math.ceil(p * (1 + v["plus"][s] / 100)))
    return {"du": a.isoformat(), **out}
def _ecarts(neuf, vieux, decal):
    """(premier, dernier) jour qui change ; les jours deja envoyes sont compares a la meme date."""
    ch = [i for i, x in enumerate(neuf) if i + decal >= len(vieux) or vieux[i + decal] != x]
    return (ch[0], ch[-1]) if ch else None
def envoyer(tout=False):
    """Seulement ce qui a change, un appel pour les chambres libres et un par site pour les prix. Note seulement apres l'accord de WuBook."""
    with TRAVAIL:
        g = reglage()
        if len(g.get("chambres") or {}) != len(vente.NOMS) or len(g.get("grilles") or {}) != len(vente.SITES): raise Refus("Appuyez d'abord sur « Préparer les chambres »")
        w = voulu()
        if w is None: raise Refus("La liste des chambres occupées n'arrive plus de Pamiers : rien n'est envoyé")
        e = {} if tout else lire("envoye.json", {}); d0 = date.fromisoformat(w["du"]); decal = (d0 - date.fromisoformat(e["du"])).days if e.get("du") else 0; fait = 0; ok = False
        neuf = {"du": w["du"]}; fr = lambda i: (d0 + timedelta(i)).strftime("%d/%m/%Y")
        for cle in ("d", *vente.SITES):
            av = e.get(cle) or {}; ec = {t: _ecarts(w[cle][t], av.get(t) or [], decal) for t in vente.NOMS}; ec = {t: x for t, x in ec.items() if x}
            if ec:
                if not ok: peut_ecrire(); ok = True
                a, b = min(x[0] for x in ec.values()), max(x[1] for x in ec.values())
                if cle == "d": appel("update_avail", fr(a), [{"id": int(g["chambres"][t]), "days": [{"avail": x} for x in w["d"][t][a:b + 1]]} for t in ec])
                else: appel("update_plan_prices", int(g["grilles"][cle]), fr(a), {str(g["chambres"][t]): w[cle][t][a:b + 1] for t in ec})
                fait += 1
            neuf[cle] = w[cle]; ecrire("envoye.json", {**{k: ({t: (v.get(t) or [])[decal:] for t in v} if isinstance(v, dict) else v) for k, v in e.items()}, **neuf})
        ETAT.update(envoi=time.strftime("%d/%m %H:%M"), appels=fait); return f"✅ Envoyé à WuBook ({fait} envoi(s))." if fait else "✅ WuBook est déjà à jour."
def comparer():
    """Controle : relit 30 jours chez WuBook et compare avec ce que le Coeur veut. Un ecart -> tout est renvoye."""
    g = reglage(); w = voulu()
    if w is None or not g.get("chambres") or not lire("envoye.json", {}): return 0
    a = date.fromisoformat(w["du"]); r = appel("fetch_rooms_values", a.strftime("%d/%m/%Y"), (a + timedelta(29)).strftime("%d/%m/%Y"), [int(i) for i in g["chambres"].values()]); env = lire("envoye.json", {}); n = 0
    for t, i in g["chambres"].items():
        l = r.get(str(i)) or []; n += sum(1 for x, y in zip(l, env["d"][t]) if int(x.get("avail") or 0) != y)
    ETAT["ecarts"] = n; return n

# ---------- Reservations recues ----------
def _propre(r):
    """Ce qu'on garde : jamais de carte bancaire (les champs inconnus « ancillary » sont jetes)."""
    j = lambda x: datetime.strptime(x, "%d/%m/%Y").date().isoformat()
    return {"code": str(r["reservation_code"]), "site": r.get("id_channel"), "ref": str(r.get("channel_reservation_code") or ""), "du": j(r["date_arrival"]), "au": j(r["date_departure"]), "rooms": [x.strip() for x in str(r.get("rooms") or "").split(",") if x.strip()],
            "nom": f"{r.get('customer_name') or ''} {r.get('customer_surname') or ''}".strip()[:80], "tel": str(r.get("customer_phone") or "")[:30], "mail": str(r.get("customer_mail") or "")[:120], "pays": str(r.get("customer_country") or "")[:30], "note": str(r.get("customer_notes") or "")[:400],
            "adultes": r.get("men"), "enfants": r.get("children"), "montant": r.get("amount"), "monnaie": r.get("currency"), "payeur": (r.get("channel_data") or {}).get("paymodel") if isinstance(r.get("channel_data"), dict) else None,
            "etat": "annulee" if int(r.get("status") or 1) in (3, 5, 6) else "active", "remplace": str(r.get("modified_reservations") or ""), "modifiee": bool(r.get("was_modified")), "recu": time.time()}
def garder(l):
    with V:
        d = lire("resas.json", {}); codes = []
        for r in l:
            x = _propre(r); v = d.get(x["code"]) or {}
            d[x["code"]] = {**x, "dit": v.get("dit") if v.get("etat") == x["etat"] else None, "integree": v.get("integree")}; codes.append(int(x["code"]))
        lim = (date.today() - timedelta(days=60)).isoformat(); ecrire("resas.json", {k: x for k, x in d.items() if x["au"] >= lim}); return codes
def recevoir(code=None):
    """Un avis recu -> cette reservation. Sinon tout ce qui n'est pas encore lu. Marque lu SEULEMENT apres l'avoir garde."""
    if code: r = appel("fetch_booking", int(code), 1); garder(r if isinstance(r, list) else [r]); return 1
    n = 0
    for _ in range(20):
        l = appel("fetch_new_bookings", 1, 0)
        if not l: break
        appel("mark_bookings", garder(l)); n += len(l)
        if len(l) < 120: break
    return n
def prevenir(r):
    import taches as T
    with V: d = lire("resas.json", {}); ids = {str(i): t for t, i in (reglage().get("chambres") or {}).items()}
    for k, x in d.items():
        if x.get("dit") or x["au"] < date.today().isoformat(): continue
        fr = lambda j: f"{j[8:]}/{j[5:7]}/{j[:4]}"; ty = ", ".join(vente.NOMS.get(ids.get(str(c)), "chambre inconnue") for c in x["rooms"])
        T.envoyer_mail(r, T.POUR_IVO, ("❌ Annulation" if x["etat"] == "annulee" else "🛎️ Réservation") + " reçue par WuBook",
                       f"Bonjour Ivo,\n\n{x['nom']}, {x['tel']}\n{ty}, du {fr(x['du'])} au {fr(x['au'])}\nMontant : {x['montant']} {x['monnaie']}\nRéférence du site : {x['ref']}\n" + ("Modification d'une réservation : l'ancienne est annulée, une nouvelle la remplace.\n" if x["remplace"] or x["modifiee"] else "") + "\nPhase d'essai : elle n'est PAS encore mise toute seule sur notre page.\n\nLe Cœur")
        with V: d2 = lire("resas.json", {}); d2[k]["dit"] = True; ecrire("resas.json", d2)
def avis(q):
    """Appele par WuBook (POST rcode, lcode). Reponse immediate, le travail se fait apres. Sans le bon secret : ignore."""
    g = lire("reglage.json", {})
    if not g.get("secret") or not secrets.compare_digest(str(q.get("s") or "").encode(), g["secret"].encode()): return False
    if str(q.get("lcode")) == str(g.get("lcode")) and str(q.get("rcode") or "").isdigit() and len(AVIS) < 200: AVIS.append(str(q["rcode"]))
    return True
def brancher_avis():
    g = reglage()
    if not g.get("secret"): g = reglage(secret=secrets.token_urlsafe(24))
    appel("push_activation", RETOUR + "?s=" + g["secret"]); reglage(avis=True)

# ---------- Toutes les 20 secondes ----------
def tour(r, T={"envoi": 0, "resas": 0, "controle": 0, "compare": 0}):
    g = reglage(); t = time.time()
    if not g.get("jeton"): return
    while AVIS:
        recevoir(AVIS[0]); AVIS.pop(0)
    if t - T["controle"] > 3600: controler(); T["controle"] = t
    if g.get("marche"):
        if not g.get("avis"): brancher_avis()
        if t - T["resas"] > 7200: recevoir(); T["resas"] = t
        if t - T["envoi"] > LOT: T["envoi"] = t; envoyer()
        if t - T["compare"] > 6 * 3600:
            T["compare"] = t
            if comparer(): envoyer(True)   # reparation toute seule
        prevenir(r)
def boucle(reglages):
    pannes = 0
    while True:
        try: tour(reglages()); pannes = 0; ETAT["erreur"] = ""
        except Exception as x:
            pannes += 1; ETAT["erreur"] = f"{time.strftime('%d/%m %H:%M')} {x if isinstance(x, Refus) else type(x).__name__}"[:180]
            if pannes == 10 and reglage().get("marche"):
                try: import taches as T; T.envoyer_mail(reglages(), T.POUR_IVO, "⚠️ WuBook ne marche plus", f"Bonjour Ivo,\n\n{ETAT['erreur']}\n\nLe Cœur continue d'essayer.\n\nLe Cœur")
                except Exception: pass
        time.sleep(20 if pannes < 3 else 120)

# ---------- Page /wubook ----------
def action(d):
    q = d.get("quoi")
    if q == "relier": return relier(d.get("jeton"), d.get("lcode"))
    if q == "verifier": controler(); return "✅ WuBook répond."
    if q == "preparer": return preparer()
    if q == "essai": m = envoyer(); reglage(marche=True); return m + " Le Cœur continue tout seul toutes les 5 minutes."
    if q == "arreter": reglage(marche=False, ouvert=False); return "Envoi arrêté. WuBook garde les derniers chiffres reçus."
    if q == "ouvrir":
        if not lire("envoye.json", {}): raise Refus("Faites d'abord l'essai")
        reglage(ouvert=True, marche=True); return "Envoi ouvert : le Cœur envoie aussi aux sites branchés."
    raise Refus("Bouton inconnu")
def page(message=""):
    e = lambda x: html.escape(str(x), quote=True); g = reglage(); relie = bool(g.get("jeton")); pret = len(g.get("chambres") or {}) == len(vente.NOMS) and len(g.get("grilles") or {}) == len(vente.SITES)
    b = lambda k, t, c="gros": f'<form method=post><input type=hidden name=quoi value={k}><button class="{c}">{t}</button></form>'
    out = f"<div class=carte style='font-size:20px'><b>{e(message)}</b></div>" if message else ""
    cases = '''<form method=post autocomplete=off><input type=hidden name=quoi value=relier><label>Jeton WuBook (Wired token)</label><input name=jeton type=password autocomplete=off placeholder="cliquez ici, puis Ctrl + V">
<label>Numéro d'hôtel (Hotel ID)</label><input name=lcode inputmode=numeric autocomplete=off placeholder="des chiffres"><button class="gros vert">Relier WuBook</button></form>'''
    if not relie:
        return out + f'''<div class=carte><h2>Relier WuBook</h2><p>Quand WuBook aura ouvert votre compte :</p><a class="gros gris" href="https://wubook.net/wauth/wauth/dash/wired/" target=_blank rel=noopener>1. Ouvrir WuBook et créer le jeton</a>
<a class="gros gris" href="https://wubook.net/wauth/wauth/dash/admin/?s=prop" target=_blank rel=noopener>2. Voir le numéro d'hôtel</a><p><b>3. Collez les deux ici :</b></p>{cases}<p>Le Cœur lit seulement. Rien ne change chez Booking, Expedia ou Agoda.</p></div>'''
    etape = "ouvert : les sites branchés reçoivent les prix du Cœur" if g.get("ouvert") else "essai en marche" if g.get("marche") else "prêt pour l'essai" if pret else "relié, rien n'est encore créé"
    l = f'''<p><b>État : {etape}</b></p><p>Sites branchés chez WuBook : {e(", ".join(ETAT.get("sites") or []) or "aucun")}</p><p>Dernier envoi : {e(ETAT.get("envoi") or "aucun")}</p>'''
    if ETAT.get("erreur"): l += f"<p>⚠️ {e(ETAT['erreur'])}</p>"
    if not pret: l += b("preparer", "Préparer les chambres et les prix", "gros vert")
    elif not g.get("marche"): l += b("essai", "Commencer l'essai", "gros vert")
    else: l += b("arreter", "Arrêter l'envoi", "gros gris") + ("" if g.get("ouvert") else "<details><summary>Ouvrir l'envoi vers les sites (à la fin des essais)</summary>" + b("ouvrir", "Ouvrir pour de vrai") + "</details>")
    res = "".join(f"<tr><td>{e(x['nom'])}</td><td>{e(x['du'])} → {e(x['au'])}</td><td>{'annulée' if x['etat'] == 'annulee' else 'active'}</td></tr>" for x in sorted(lire("resas.json", {}).values(), key=lambda x: -x["recu"])[:15])
    return out + f"<div class=carte><h2>WuBook</h2>{l}{b('verifier', 'Vérifier maintenant', 'gros gris')}<details><summary>Changer le jeton</summary>{cases}</details></div>" + (f"<div class=carte><h2>Réservations reçues</h2><table>{res}</table></div>" if res else "")
def etat():
    """Pour /sante : aucune donnee client, aucun jeton."""
    try:
        g = reglage(); d = lire("resas.json", {})
        return {**ETAT, "relie": bool(g.get("jeton")), "prepare": len(g.get("chambres") or {}) == len(vente.NOMS), "marche": bool(g.get("marche")), "ouvert": bool(g.get("ouvert")), "avis": bool(g.get("avis")), "reservations": len(d), "actives": len(actives())}
    except Exception as x: return {"erreur": type(x).__name__}
