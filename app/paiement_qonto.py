# Projet 2027 - paiement en ligne par les liens de paiement Qonto (28/12/2026, demande d'Ivo : essai seulement, pas le choix final).
# Page /paiement (code a 6 chiffres) : etat du branchement, lien d'essai de 1 euro cree SEULEMENT quand Ivo appuie, suivi « paye ».
# 01/01/2027 : Qonto n'accepte PAS la cle API (Reglages n° 5) pour les liens de paiement, seulement une autorisation OAuth :
#   application « Coeur La Rocade » declaree sur developers.qonto.com (usage « Automate your business operations »), puis bouton « Autoriser Qonto ».
#   Identifiants et jetons : /data/paiement/oauth.json (lisible par le serveur seul), jamais ici, jamais affiches, jamais dans un journal.
# Rien n'est relie au site des clients. Cle Qonto : Reglages n° 5, jamais dans ce depot ni dans un journal.
# Aucune relance automatique d'une creation : si Qonto ne repond pas, on ne sait pas si le lien existe (jamais deux liens).
import hmac, html, json, os, secrets, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime
DOSSIER = "/data/paiement"
URL = "https://thirdparty.qonto.com/v2/"
MONTANT = "1.00"
V = threading.RLock(); ETAT = {}
FINIS = ("paid", "expired", "canceled")
MOTS = {"open": "en attente du paiement", "processing": "paiement en cours", "paid": "✅ payé", "expired": "expiré", "canceled": "annulé"}
BRANCHE = {"enabled": "✅ Les liens de paiement Qonto sont activés.", "pending": "⏳ Demande envoyée : Qonto et Mollie vérifient votre dossier.",
           "disabled": "❌ Les liens de paiement ne sont pas activés dans Qonto.", "not_connected": "❌ Les liens de paiement ne sont pas encore activés dans Qonto."}

class Refus(Exception): pass
class Aller(Exception):
    """La page doit envoyer le navigateur a cette adresse."""

# ---------- Autorisation OAuth de Qonto ----------
RETOUR = "https://200-234-73-222.sslip.io/paiement/retour"
AUTORISER, JETONS = "https://oauth.qonto.com/oauth2/auth", "https://oauth.qonto.com/oauth2/token"
NOM = "Mozilla/5.0 (compatible; CoeurLaRocade/1.0; +https://200-234-73-222.sslip.io)"   # sans nom de programme, la porte d'entree de Qonto repond 403 (01/01/2027)
DROITS = "offline_access payment_link.read payment_link.write"   # le strict minimum : ni virement, ni lecture du compte
def oauth():
    try:
        with open(os.path.join(DOSSIER, "oauth.json")) as h: return json.load(h)
    except FileNotFoundError: return {}
def oauth_garder(o):
    os.makedirs(DOSSIER, exist_ok=True); t = os.path.join(DOSSIER, "oauth.json.tmp")
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as h: json.dump(o, h); h.flush(); os.fsync(h.fileno())
    os.replace(t, os.path.join(DOSSIER, "oauth.json"))
def jeton_demander(o, **corps):
    d = urllib.parse.urlencode({"client_id": o["client"], "client_secret": o["secret"], **corps}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(JETONS, data=d, headers={"User-Agent": NOM, "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}), timeout=30) as h: j = json.loads(h.read())
    except urllib.error.HTTPError as x:
        b = x.read()[:4000]
        try: c = str(json.loads(b).get("error", ""))[:40]
        except Exception: c = "bloqué avant d'arriver chez Qonto" if x.code == 403 and (b"<html" in b.lower() or b"cloudflare" in b.lower() or b"error code" in b.lower()) else ""
        import re
        brut = re.sub(r"<(script|style).*?</\1>|<[^>]+>|\s+", " ", b.decode("utf-8", "replace"), flags=re.S)
        for v in (o["client"], o["secret"], *corps.values()): brut = brut.replace(str(v), "…")
        ETAT["refus"] = {"quand": time.strftime("%d/%m %H:%M:%S"), "etape": corps.get("grant_type"), "http": x.code, "serveur": str(x.headers.get("server"))[:30], "type": str(x.headers.get("content-type"))[:40], "cf": str(x.headers.get("cf-mitigated"))[:20], "texte": re.sub(r"[A-Za-z0-9_\-]{24,}", "…", " ".join(brut.split()))[:220]}
        if c == "invalid_client" and not o.get("essai"): o["bon"] = False; oauth_garder(o)   # la page redemande le code
        if c == "invalid_grant" and "refresh_token" in corps: o.pop("refresh", None); o.pop("acces", None); oauth_garder(o)
        raise Refus({"invalid_client": "Qonto refuse l'identifiant ou le code secret de l'application", "invalid_grant": "L'autorisation n'est plus valable : appuyez sur « Autoriser Qonto »",
                     "invalid_scope": "Il manque les droits « payment_link » dans l'application Qonto"}.get(c, f"Qonto n'a pas donné l'autorisation ({x.code} {c})")) from None
    if not j.get("access_token"): raise Refus("La réponse de Qonto n'est pas celle attendue")
    o["acces"], o["fin"] = j["access_token"], time.time() + int(j.get("expires_in") or 3600)
    if j.get("refresh_token"): o["refresh"] = j["refresh_token"]   # sert une seule fois : le nouveau est garde tout de suite
    oauth_garder(o); return o["acces"]
def jeton(neuf=False):
    with V:
        o = oauth()
        if not (o.get("client") and o.get("secret")): raise Refus("Le Cœur n'est pas encore déclaré chez Qonto")
        if o.get("acces") and not neuf and o.get("fin", 0) > time.time() + 120: return o["acces"]
        if not o.get("refresh"): raise Refus("Appuyez sur « Autoriser Qonto »")
        return jeton_demander(o, grant_type="refresh_token", refresh_token=o["refresh"])
def declarer(client, secret, r=None):
    client, secret = (client or "").strip(), (secret or "").strip(); r = r or {}
    ETAT["colle"] = {"quand": time.strftime("%d/%m %H:%M:%S"), "signes": len(secret), "resultat": "refuse"}   # jamais le code lui-meme
    if not secret: raise Refus("La case était vide : rien n'a été collé. Copiez le code dans Qonto, puis recommencez")
    if secret == (r.get("qonto_cle") or "").strip(): raise Refus("C'est l'ancienne clé de tout à l'heure qui s'est collée, pas le nouveau code. Dans Qonto, appuyez sur « copier » à droite de « Client secret »")
    if secret == (client or oauth().get("client")): raise Refus("C'est l'identifiant (Client ID) qui s'est collé. Il faut le code de la ligne en dessous : « Client secret »")
    with V:
        o = oauth(); client = client or o.get("client", ""); secret = secret or o.get("secret", "")
        if not (8 <= len(client) <= 200 and 8 <= len(secret) <= 300) or any(c.isspace() or c in "*\u2022\u25cf" for c in client + secret): raise Refus("Il faut l'identifiant ET le code secret, copiés en entier")
        # controle tout de suite : avec un faux code, Qonto repond « invalid_client » seulement si l'identifiant ou le secret est mauvais
        try: jeton_demander({"client": client, "secret": secret, "essai": True}, grant_type="authorization_code", code="verification", redirect_uri=RETOUR)
        except Refus as x:
            if "code secret" in str(x): raise Refus(f"Ce n'est pas le bon code ({len(secret)} signes collés). Recopiez la ligne « Client secret » dans Qonto et recommencez") from None
        except OSError: raise Refus("Qonto n'a pas répondu. Recommencez dans une minute") from None
        ETAT["colle"]["resultat"] = "bon"
        oauth_garder({"client": client, "secret": secret, "bon": True} if (client, secret) != (o.get("client"), o.get("secret")) else {**o, "bon": True})
def autoriser():
    with V:
        o = oauth()
        if not (o.get("client") and o.get("secret")): raise Refus("Collez d'abord l'identifiant et le code secret de l'application")
        o["etat"], o["etat_le"] = secrets.token_hex(32), time.time(); oauth_garder(o)
    raise Aller(AUTORISER + "?" + urllib.parse.urlencode({"client_id": o["client"], "redirect_uri": RETOUR, "response_type": "code", "scope": DROITS, "state": o["etat"]}))
def retour(q, r):
    """Qonto renvoie Ivo ici apres « Autoriser »."""
    with V:
        o = oauth(); vu = o.get("dernier") or {}
        if vu.get("etat") and vu["etat"] == q.get("state") and time.time() - vu["le"] < 900:   # meme page chargee deux fois par le navigateur
            if vu["ok"]: return "✅ Qonto est autorisé."
            raise Refus(vu["dit"])
        etat, le = o.pop("etat", ""), o.pop("etat_le", 0); oauth_garder(o)
        if not etat or time.time() - le > 900 or not hmac.compare_digest(etat, q.get("state", "")): raise Refus("Cette autorisation est trop ancienne : appuyez encore sur « Autoriser Qonto »")
        if q.get("error") or not q.get("code"): raise Refus("Vous n'avez pas donné l'autorisation dans Qonto" + (f" ({q['error'][:40]})" if q.get("error") else ""))
        o["dernier"] = {"etat": etat, "le": time.time(), "ok": True, "dit": ""}
        try: jeton_demander(o, grant_type="authorization_code", code=q["code"], redirect_uri=RETOUR)
        except Exception as x:
            o["dernier"].update(ok=False, dit=str(x) if isinstance(x, Refus) else "Qonto n'a pas répondu : appuyez encore sur « Autoriser Qonto »"); oauth_garder(o); raise
    return "✅ Qonto est autorisé. " + BRANCHE.get(branchement(r), "")
def cle_api(r):
    """La cle des Reglages n° 5 est-elle bonne ? (lecture du compte seulement ; aucun chiffre garde)"""
    l, c = (r.get("qonto_login") or "").strip(), (r.get("qonto_cle") or "").strip()
    if not (l and c): return "absente"
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + "organization", headers={"User-Agent": NOM, "Authorization": f"{l}:{c}", "Accept": "application/json"}), timeout=30): return "bonne"
    except urllib.error.HTTPError as x: return "refusée" if x.code in (401, 403) else f"erreur {x.code}"
    except Exception: return "pas de réponse"

def fichier(): return os.path.join(DOSSIER, "essais.json")
def lire():
    try:
        with open(fichier()) as h: return json.load(h)
    except FileNotFoundError: return []
def ecrire(v):
    os.makedirs(DOSSIER, exist_ok=True); t = fichier() + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.replace(t, fichier())

def api(r, methode, chemin, corps=None, encore=True):
    q = urllib.request.Request(URL + chemin, method=methode, data=json.dumps(corps).encode() if corps is not None else None,
                               headers={"User-Agent": NOM, "Authorization": "Bearer " + jeton(), "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(q, timeout=30) as h: b = h.read()
        return json.loads(b) if b else {}
    except urllib.error.HTTPError as x:
        if x.code == 401 and encore: jeton(neuf=True); return api(r, methode, chemin, corps, False)   # refuse avant d'agir : on peut refaire sans risque
        try: codes = ", ".join(str(z.get("code", ""))[:60] for z in json.loads(x.read()).get("errors", []))
        except Exception: codes = ""
        sens = {401: "Qonto refuse l'autorisation", 403: "cette autorisation n'a pas le droit de faire ça", 404: "pas trouvé chez Qonto", 429: "trop de demandes, à refaire plus tard"}.get(x.code, "Qonto a répondu par une erreur")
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

def en_route(x): return x["statut"] == "paid" and x.get("lien") == "processing"
def suivre(r, tout=True):
    """Relit les essais pas finis. « Payé » seulement si Qonto montre un paiement « paid » du bon montant.
    Vu en vrai le 01/01/2027 : la carte est payee tout de suite, mais le LIEN reste « processing » ensuite ; on regarde donc le paiement, pas le lien.
    Le lien est relu apres (toutes les 15 min) pour savoir quand Qonto a fini."""
    with V: ids = [x["id"] for x in lire() if x["statut"] not in FINIS or (tout and en_route(x))]
    for i in ids:
        q = urllib.parse.quote(i, safe=""); d = api(r, "GET", "payment_links/" + q); lien = s = (d.get("payment_link") or d).get("status"); bons = []
        if s in ("paid", "processing"):
            ps = api(r, "GET", f"payment_links/{q}/payments").get("payments") or []
            ETAT["suivi"] = {"quand": time.strftime("%d/%m %H:%M:%S"), "lien": s, "paiements": [{"statut": p.get("status"), "montant": p.get("amount"), "moyen": p.get("payment_method"), "paye_le": p.get("paid_at")} for p in ps[:5]]}   # aucune donnee du client
            bons = [p for p in ps if p.get("status") == "paid" and (p.get("amount") or {}).get("currency") == "EUR" and float(p["amount"].get("value") or 0) == float(MONTANT)]
            s = "paid" if bons else "processing"
        with V:
            l = lire()
            for x in l:
                if x["id"] == i and s:
                    if x["statut"] == "paid": s = "paid"   # deja paye : ne redevient jamais « en cours »
                    elif s == "paid":
                        try: x["paye_en"] = max(1, round(datetime.fromisoformat(bons[0]["paid_at"].replace("Z", "+00:00")).timestamp() - x["cree"]))
                        except Exception: x["paye_en"] = round(time.time() - x["cree"])
                    x["statut"], x["lien"] = s, lien; x["vu"] = time.strftime("%d/%m %H:%M")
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
            if ouverts: suivre(r, False)
            if time.time() - dernier > 900: dernier = time.time(); ETAT["cle_api"] = cle_api(r); branchement(r); suivre(r)
        except Refus as x: ETAT.update(erreur=str(x), controle=time.strftime("%d/%m %H:%M"))
        except Exception as x: ETAT.update(erreur=type(x).__name__, controle=time.strftime("%d/%m %H:%M"))
        time.sleep(30)

def etat():
    try: l = lire()
    except Exception: l = []
    return {**{k: ETAT.get(k) for k in ("branchement", "moyens", "erreur", "controle", "cle_api")}, "refus": ETAT.get("refus"), "colle": ETAT.get("colle"), "suivi": ETAT.get("suivi"), "application": bool(oauth().get("client")), "autorise": bool(oauth().get("refresh")), "essais": len(l), "payes": sum(x["statut"] == "paid" for x in l)}

def action(fm, r):
    q = fm.get("quoi")
    if q == "declarer": declarer(fm.get("client"), fm.get("secret"), r); autoriser()   # bon code : on passe tout de suite chez Qonto
    if q == "autoriser": autoriser()
    if q == "creer": creer(r); return "Lien d'essai prêt : appuyez sur le bouton vert « Payer 1 € »."
    if q == "annuler": annuler(r); return "Essai annulé."
    if q == "controler": ETAT["cle_api"] = cle_api(r); s = branchement(r); suivre(r); return BRANCHE.get(s, "Réponse de Qonto inconnue.")
    raise Refus("Bouton inconnu")

def page(message=""):
    e = lambda x: html.escape(str(x), quote=True); l = lire(); ouvert = next((x for x in l if x["statut"] not in FINIS), None); s = ETAT.get("branchement")
    b = lambda k, t, c="gros": f'<form method=post><input type=hidden name=quoi value={k}><button class="{c}">{t}</button></form>'
    o = oauth(); decl, aut = bool(o.get("client") and o.get("secret") and o.get("bon")), bool(o.get("refresh"))
    cases = f'''<form method=post autocomplete=off><input type=hidden name=quoi value=declarer><label>Identifiant de l'application (Client ID)</label><input name=client type=password autocomplete=off placeholder="coller ici">
<label>Code secret de l'application (Client secret)</label><input name=secret type=password autocomplete=off placeholder="coller ici"><button class="gros vert">Enregistrer</button></form>'''
    if not aut and not decl and o.get("client"):   # une seule case, un seul bouton
        return (f"<div class=carte style='font-size:20px'><b>{e(message)}</b></div>" if message else "") + '''<div class=carte><h2>Collez le code secret de Qonto</h2><form method=post autocomplete=off><input type=hidden name=quoi value=declarer>
<input name=secret type=password autocomplete=off autofocus placeholder="cliquez ici, puis Ctrl + V" style="border:4px solid #2e7d32;font-size:24px;padding:22px"><button class="gros vert" style="font-size:26px;padding:28px">Valider</button></form><p>Si le code est bon, Qonto s'ouvre tout seul : choisissez <b>MASEHO</b>, puis acceptez.</p></div>'''
    if not aut:
        corps = (b("autoriser", "Autoriser Qonto", "gros vert") + "<p>Qonto s'ouvre : choisissez <b>MASEHO</b>, puis acceptez. Le Cœur pourra seulement créer des liens de paiement et voir s'ils sont payés. Il ne peut faire aucun virement.</p><details><summary>Changer l'application</summary>" + cases + "</details>"
                 if decl else f'<a class="gros gris" href="https://developers.qonto.com/" target=_blank rel=noopener>1. Ouvrir le site Qonto des logiciels</a><p>Adresse de retour à donner à Qonto :<br><b style="overflow-wrap:anywhere">{e(RETOUR)}</b></p><p><b>2. Collez ici les deux codes donnés par Qonto :</b></p>{cases}')
        return (f"<div class=carte><b>{e(message)}</b></div>" if message else "") + f"<div class=carte><h2>Relier Qonto au Cœur</h2>{corps}</div>"
    if ouvert and ouvert["statut"] == "processing": suite = "<p><b>⏳ Le paiement est fait, Qonto finit de le confirmer.</b> Ne payez pas une deuxième fois. Cette page se met à jour toute seule.</p>"
    elif ouvert: suite = f'<a class="gros vert" href="{e(ouvert["url"])}" target=_blank rel=noopener>Payer 1 € (essai)</a><p>Vraie carte, vrai paiement de 1 €. Il arrive sur votre compte Qonto, moins les frais.</p>{b("annuler", "Annuler cet essai", "gros gris")}'
    elif s == "enabled": suite = b("creer", "Créer un essai de 1 €", "gros vert")
    else: suite = '<a class="gros vert" href="https://app.qonto.com/" target=_blank rel=noopener>Ouvrir Qonto</a><p>Dans Qonto : <b>Liens de paiement</b>, puis <b>Activer</b>. Lisez le contrat avant d\'accepter.</p>'
    li = "".join(f'<tr><td>{time.strftime("%d/%m %H:%M", time.localtime(x["cree"]))}</td><td>{e(MOTS.get(x["statut"], x["statut"]))}{" en " + str(max(1, round(x["paye_en"] / 60))) + " min" if x.get("paye_en") else ""}{"<br>⏳ argent en route vers le compte" if en_route(x) else ""}</td></tr>' for x in l[:20])
    return (f"<div class=carte><b>{e(message)}</b></div>" if message else "") + f'''<div class=carte><h2>Paiement Qonto (essai)</h2><p><b>{e(BRANCHE.get(s, "Pas encore de réponse de Qonto."))}</b></p>{"<p>⚠️ " + e(ETAT["erreur"]) + "</p>" if ETAT.get("erreur") else ""}
<p>Essai seulement : les clients ne voient rien.</p>{suite}{b("controler", "Vérifier maintenant", "gros gris")}</div>''' + (f"<div class=carte><h2>Essais</h2><table>{li}</table></div>" if li else "")
