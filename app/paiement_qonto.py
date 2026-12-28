# Projet 2027 - paiement en ligne par les liens de paiement Qonto (28/12/2026, demande d'Ivo : essai seulement, pas le choix final).
# Page /paiement (code a 6 chiffres) : etat du branchement, lien d'essai de 1 euro cree SEULEMENT quand Ivo appuie, suivi « paye ».
# Rien n'est relie au site des clients. Cle Qonto : Reglages n° 5, jamais dans ce depot ni dans un journal.
# Aucune relance automatique d'une creation : si Qonto ne repond pas, on ne sait pas si le lien existe (jamais deux liens).
import html, json, os, threading, time, urllib.error, urllib.parse, urllib.request
DOSSIER = "/data/paiement"
URL = "https://thirdparty.qonto.com/v2/"
MONTANT = "1.00"
V = threading.RLock(); ETAT = {}
FINIS = ("paid", "expired", "canceled")
MOTS = {"open": "en attente du paiement", "processing": "paiement en cours", "paid": "✅ payé", "expired": "expiré", "canceled": "annulé"}
BRANCHE = {"enabled": "✅ Les liens de paiement Qonto sont activés.", "pending": "⏳ Demande envoyée : Qonto et Mollie vérifient votre dossier.",
           "disabled": "❌ Les liens de paiement ne sont pas activés dans Qonto.", "not_connected": "❌ Les liens de paiement ne sont pas encore activés dans Qonto."}

class Refus(Exception): pass

def fichier(): return os.path.join(DOSSIER, "essais.json")
def lire():
    try:
        with open(fichier()) as h: return json.load(h)
    except FileNotFoundError: return []
def ecrire(v):
    os.makedirs(DOSSIER, exist_ok=True); t = fichier() + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.replace(t, fichier())

def api(r, methode, chemin, corps=None):
    login, cle = (r.get("qonto_login") or "").strip(), (r.get("qonto_cle") or "").strip()
    if not (login and cle): raise Refus("La clé Qonto n'est pas dans les Réglages (n° 5)")
    q = urllib.request.Request(URL + chemin, method=methode, data=json.dumps(corps).encode() if corps is not None else None,
                               headers={"Authorization": f"{login}:{cle}", "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(q, timeout=30) as h: b = h.read()
        return json.loads(b) if b else {}
    except urllib.error.HTTPError as x:
        try: codes = ", ".join(str(z.get("code", ""))[:60] for z in json.loads(x.read()).get("errors", []))
        except Exception: codes = ""
        sens = {401: "Qonto refuse la clé", 403: "cette clé n'a pas le droit de faire ça", 404: "pas trouvé chez Qonto", 429: "trop de demandes, à refaire plus tard"}.get(x.code, "Qonto a répondu par une erreur")
        raise Refus(f"{sens} ({x.code}{' ' + codes if codes else ''})") from None

def branchement(r):
    """Lecture seule : les liens de paiement sont-ils actives, et avec quels moyens de paiement ?"""
    s = api(r, "GET", "payment_links/connections").get("status") or "inconnu"; moyens = []
    if s == "enabled":
        for x in api(r, "GET", "payment_links/payment_methods").get("payment_link_payment_methods") or []:
            if isinstance(x, dict) and x.get("enabled", True): moyens.append(str(x.get("name") or ""))
    ETAT.update(branchement=s, moyens=moyens, erreur="", controle=time.strftime("%d/%m %H:%M")); return s

def creer(r):
    """Un lien d'essai de 1 euro, utilisable une seule fois. Un seul lien ouvert a la fois."""
    with V:
        l = lire()
        if any(x["statut"] not in FINIS for x in l): raise Refus("Il y a déjà un essai en cours : terminez-le ou annulez-le d'abord")
        if branchement(r) != "enabled": raise Refus("Il faut d'abord activer les liens de paiement dans Qonto")
        corps = {"payment_link": {"potential_payment_methods": [m for m in ("credit_card", "apple_pay") if m in ETAT["moyens"]] or ["credit_card"], "reusable": False,
                 "items": [{"title": "Essai du paiement en ligne", "type": "service", "description": "Hôtel La Rocade, essai", "quantity": 1, "measure_unit": "unit",
                            "unit_price": {"value": MONTANT, "currency": "EUR"}, "vat_rate": "0"}]}}
        try: d = api(r, "POST", "payment_links", corps)
        except (OSError, ValueError): raise Refus("Qonto n'a pas répondu. Regardez dans Qonto si le lien existe avant de recommencer") from None
        p = d.get("payment_link") or d; u = urllib.parse.urlparse(p.get("url") or "")
        if not p.get("id") or u.scheme != "https" or u.hostname != "pay.qonto.com": raise Refus("La réponse de Qonto n'est pas celle attendue")
        l.insert(0, {"id": p["id"], "url": p["url"], "statut": p.get("status") or "open", "cree": time.time(), "vu": ""}); ecrire(l)

def suivre(r):
    """Relit les essais pas finis. « Payé » seulement si Qonto le dit ET qu'un paiement du bon montant existe."""
    with V: ids = [x["id"] for x in lire() if x["statut"] not in FINIS]
    for i in ids:
        q = urllib.parse.quote(i, safe=""); d = api(r, "GET", "payment_links/" + q); s = (d.get("payment_link") or d).get("status")
        if s == "paid":
            ps = api(r, "GET", f"payment_links/{q}/payments").get("payments") or []
            bons = [p for p in ps if p.get("status") == "paid" and (p.get("amount") or {}).get("currency") == "EUR" and float(p["amount"].get("value") or 0) == float(MONTANT)]
            if not bons: s = "processing"
        with V:
            l = lire()
            for x in l:
                if x["id"] == i and s:
                    if s == "paid" and x["statut"] != "paid": x["paye_en"] = round(time.time() - x["cree"])
                    x["statut"] = s; x["vu"] = time.strftime("%d/%m %H:%M")
            ecrire(l)

def annuler(r):
    with V: ids = [x["id"] for x in lire() if x["statut"] not in FINIS]
    for i in ids: api(r, "PATCH", f"payment_links/{urllib.parse.quote(i, safe='')}/deactivate")
    suivre(r)

def boucle(reglages):
    dernier = 0
    while True:
        try:
            r = reglages(); ouverts = any(x["statut"] not in FINIS for x in lire())
            if ouverts: suivre(r)
            if time.time() - dernier > 900: dernier = time.time(); branchement(r)
        except Refus as x: ETAT.update(erreur=str(x), controle=time.strftime("%d/%m %H:%M"))
        except Exception as x: ETAT.update(erreur=type(x).__name__, controle=time.strftime("%d/%m %H:%M"))
        time.sleep(30)

def etat():
    try: l = lire()
    except Exception: l = []
    return {**{k: ETAT.get(k) for k in ("branchement", "moyens", "erreur", "controle")}, "essais": len(l), "payes": sum(x["statut"] == "paid" for x in l)}

def action(fm, r):
    q = fm.get("quoi")
    if q == "creer": creer(r); return "Lien d'essai prêt : appuyez sur le bouton vert « Payer 1 € »."
    if q == "annuler": annuler(r); return "Essai annulé."
    if q == "controler": s = branchement(r); suivre(r); return BRANCHE.get(s, "Réponse de Qonto inconnue.")
    raise Refus("Bouton inconnu")

def page(message=""):
    e = lambda x: html.escape(str(x), quote=True); l = lire(); ouvert = next((x for x in l if x["statut"] not in FINIS), None); s = ETAT.get("branchement")
    b = lambda k, t, c="gros": f'<form method=post><input type=hidden name=quoi value={k}><button class="{c}">{t}</button></form>'
    if ouvert: suite = f'<a class="gros vert" href="{e(ouvert["url"])}" target=_blank rel=noopener>Payer 1 € (essai)</a><p>Vraie carte, vrai paiement de 1 €. Il arrive sur votre compte Qonto, moins les frais.</p>{b("annuler", "Annuler cet essai", "gros gris")}'
    elif s == "enabled": suite = b("creer", "Créer un essai de 1 €", "gros vert")
    else: suite = '<a class="gros vert" href="https://app.qonto.com/" target=_blank rel=noopener>Ouvrir Qonto</a><p>Dans Qonto : <b>Liens de paiement</b>, puis <b>Activer</b>. Lisez le contrat avant d\'accepter.</p>'
    li = "".join(f'<tr><td>{time.strftime("%d/%m %H:%M", time.localtime(x["cree"]))}</td><td>{e(MOTS.get(x["statut"], x["statut"]))}{" en " + str(max(1, round(x["paye_en"] / 60))) + " min" if x.get("paye_en") else ""}</td></tr>' for x in l[:20])
    return (f"<div class=carte><b>{e(message)}</b></div>" if message else "") + f'''<div class=carte><h2>Paiement Qonto (essai)</h2><p><b>{e(BRANCHE.get(s, "Pas encore de réponse de Qonto."))}</b></p>{"<p>⚠️ " + e(ETAT["erreur"]) + "</p>" if ETAT.get("erreur") else ""}
<p>Essai seulement : les clients ne voient rien.</p>{suite}{b("controler", "Vérifier maintenant", "gros gris")}</div>''' + (f"<div class=carte><h2>Essais</h2><table>{li}</table></div>" if li else "")
