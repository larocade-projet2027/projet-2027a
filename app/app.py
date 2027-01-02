# Projet 2027 - application du serveur (Python standard, sans dependances).
# Code d'entree a 6 chiffres, reglages (cles gardees sur le serveur, jamais sur GitHub),
# factures 115 et Conseil Departemental via VosFactures.
import hashlib, hmac, html, json, os, re, secrets, smtplib, ssl, time, urllib.error, urllib.parse, urllib.request
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading as _th
VERROU_GMX_COMPTE = _th.Lock()
VERROU_PEC = _th.Lock()  # 14/12/2026 : une seule creation 115 / Departement a la fois

DATA = "/data"
PAGES = "/srv/telephone"
REGLAGES = os.path.join(DATA, "reglages.json")
SESSIONS = os.path.join(DATA, "sessions.json")
ESSAIS = {}  # adresse -> [nombre, depuis]

DEFAUTS = {
    "vf_domaine": "cordes.vosfactures.fr",
    "gmail_adresse": "comptabilite.larocade@gmail.com",
    "dest_115": "sabine.rives@herissonbellor.fr, elodie.sanchez@herissonbellor.fr",
    "dest_cd": "dsd.daab.ase.insertion@ariege.fr",
    "cc_cd": "daefp.dsd@ariege.fr",
    "mots_115": "herisson, hérisson, bellor",
    "mots_cd": "département, departement",
    "client_115": "224377004, 288803423",
    "client_cd": "108938952",
    "sms_login": "",
    "httpsms_de": "",
    "wifi_code": "",
}
SECRETS_CHAMPS = ("vf_cle", "gmail_code", "sms_mdp", "httpsms_cle", "autres_boites", "qonto_login", "qonto_cle", "channex_cle")

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.chmod(t, 0o600); os.replace(t, f)

# ---------- Coffre des codes secrets ----------
# Chaque code qui a marche est garde (10 derniers par case, fichier lisible seulement par le serveur, jamais affiche).
# Un code ne peut pas etre efface depuis la page : on peut seulement le remplacer, et seulement par un code qui marche.
COFFRE = os.path.join(DATA, "coffre.json")
MASQUES = ("*", "\u2022", "\u25cf")  # codes recopies caches par des etoiles ou des points

def coffre_garder(k, v):
    if not v: return
    c = lire(COFFRE, {}); l = [x for x in c.get(k, []) if x.get("v") != v]
    l.append({"v": v, "date": time.strftime("%d/%m/%Y %H:%M")}); c[k] = l[-10:]; ecrire(COFFRE, c)

def test_vf(cle, domaine):
    for essai in range(3):  # VosFactures repond parfois 401 au hasard : 3 essais avant de dire que le code est refuse
        try:
            u = f"https://{domaine}/invoices.json?" + urllib.parse.urlencode({"per_page": 1, "api_token": cle})
            with urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=30) as h: json.load(h)
            return True
        except Exception: time.sleep(3 * (essai + 1))
    return False

def test_gmail(adresse, code):
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s: s.login(adresse, code)
        return True
    except Exception: return False

def reglages():
    r = dict(DEFAUTS); r.update(lire(REGLAGES, {})); return r

def hacher(code, sel): return hashlib.pbkdf2_hmac("sha256", code.encode(), bytes.fromhex(sel), 200000).hex()

STYLE = """<style>*{box-sizing:border-box}body{margin:0;font-family:-apple-system,system-ui,sans-serif;background:#f4f1ea;color:#222}
header{background:#1f3a5f;color:#fff;padding:20px 18px;text-align:center}header h1{margin:0;font-size:25px}header a{color:#fff}
main{padding:16px;max-width:720px;margin:0 auto}.carte{background:#fff;border-radius:16px;padding:18px;margin-bottom:14px;box-shadow:0 2px 6px rgba(0,0,0,.08)}
label{display:block;font-weight:700;margin:14px 0 6px;font-size:17px}input{width:100%;font-size:20px;padding:14px;border:2px solid #ccc;border-radius:12px}
.gros{display:block;width:100%;border:0;border-radius:16px;padding:20px;margin:16px 0 0;font-size:21px;font-weight:700;background:#1f3a5f;color:#fff;text-align:center;text-decoration:none}
.vert{background:#2e7d32}.gris{background:#fff;color:#1f3a5f;border:2px solid #1f3a5f}.ok{color:#2e7d32;font-weight:700}.ko{color:#c62828;font-weight:700}
small{color:#777}table{width:100%;border-collapse:collapse;font-size:15px}td,th{padding:8px 6px;border-bottom:1px solid #eee;text-align:left}</style>"""

def page(titre, corps, retour=True):
    lien = '<br><a href="/">← Accueil</a>' if retour else ""
    return f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{titre}</title>{STYLE}</head><body><header><h1>{titre}</h1>{lien}</header><main>{corps}</main></body></html>'

def vf(chemin, params=None):
    r = reglages()
    if not r.get("vf_cle"): raise RuntimeError("Clé VosFactures pas encore enregistrée")
    p = dict(params or {}); p["api_token"] = r["vf_cle"]
    url = f"https://{r['vf_domaine']}/{chemin}?{urllib.parse.urlencode(p)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=30) as h:
        return json.load(h)

def factures_recentes(jours=75):
    d1 = (date.today() - timedelta(days=jours)).isoformat()
    tout, n = [], 1
    while n <= 20:
        lot = vf("invoices.json", {"period": "more", "date_from": d1, "date_to": date.today().isoformat(), "page": n, "per_page": 100})
        tout += lot
        if len(lot) < 100: break
        n += 1
    return tout

def categorie(f, r):
    cid = str(f.get("client_id") or "")
    if cid and cid in [x.strip() for x in r["client_115"].split(",")]: return "115"
    if cid and cid in [x.strip() for x in r["client_cd"].split(",")]: return "CD"
    return None
    nom = (f.get("buyer_name") or "").lower()
    if any(m.strip() and m.strip() in nom for m in r["mots_115"].split(",")): return "115"
    if any(m.strip() and m.strip() in nom for m in r["mots_cd"].split(",")): return "CD"
    return None

import calendar

def periode_suivante(cat, auj=None):
    auj = auj or date.today()
    fin_mois = calendar.monthrange(auj.year, auj.month)[1]
    if cat == "CD":
        return date(auj.year, auj.month, 1), date(auj.year, auj.month, fin_mois)
    if auj.day <= 15:
        return date(auj.year, auj.month, 1), date(auj.year, auj.month, 15)
    return date(auj.year, auj.month, 16), date(auj.year, auj.month, fin_mois)

def chambre(f):
    for p in f.get("positions") or []:
        if (p.get("name") or "").lower().startswith("chambre"): return p
    return None

# Tarifs sociaux 2027 (lettre envoyee au 115 et au Departement le 06/12/2026) : pour les nuits a partir du 01/01/2027.
TARIFS_2027 = {48.30: 49.80, 54.00: 55.60, 59.90: 61.70, 7.20: 7.40, 10.90: 11.30, 5.90: 6.10}
def prix_periode(prix, debut):
    if debut >= date(2027, 1, 1): return TARIFS_2027.get(round(prix, 2), prix)
    return prix

def prevision(cat):
    """Derniere facture de chaque chambre pour ce client, recopiee sur la periode suivante."""
    r = reglages(); debut, fin = periode_suivante(cat); nuits = (fin - debut).days + 1
    liste = [f for f in factures_recentes(45) if categorie(f, r) == cat and f.get("kind") == "vat"]
    if not liste: return debut, fin, []
    derniere_date = max(f["issue_date"] for f in liste)
    lot = [f for f in liste if f["issue_date"] == derniere_date]
    out = []
    for f in sorted(lot, key=lambda x: x.get("number") or ""):
        d = vf(f"invoices/{f['id']}.json"); ch = chambre(d)
        if not ch: out.append({"modele": d.get("number"), "erreur": "pas de ligne Chambre"}); continue
        # Departement (27/12/2026) : un sejour de la facture modele qui finit AVANT le debut de la periode = cliente partie
        # (ex. « Sejour du 02/11 au 17/11 ») : on ne la recopie pas sur tout le mois suivant.
        if cat == "CD":
            m_fin = re.findall(r"au (\d\d)/(\d\d)/(\d{4})", d.get("title") or "")
            if m_fin:
                jj, mm, aa = m_fin[-1]
                try: fin_modele = date(int(aa), int(mm), int(jj))
                except ValueError: fin_modele = None
                if fin_modele and fin_modele < debut:
                    out.append({"modele": d.get("number"), "chambre": ch.get("name"), "personne": ch.get("description"), "nuits": 0, "lignes": [], "total": 0,
                                "repas_selon": f"❌ retiré : séjour fini le {fin_modele.strftime('%d/%m/%Y')} (partie avant la période)"})
                    continue
        q0 = float(ch.get("quantity") or 0) or 1
        lignes = []
        for p in d.get("positions") or []:
            q = round(float(p.get("quantity") or 0) / q0 * nuits, 2)
            px = prix_periode(float(p.get("price_gross") or 0), debut)
            lignes.append({"nom": p.get("name"), "detail": p.get("description"), "quantite": q, "prix_ttc": px,
                           "tva": p.get("tax"), "total": round(q * px, 2)})
        out.append({"modele": d.get("number"), "chambre": ch.get("name"), "personne": ch.get("description"), "nuits": nuits,
                    "lignes": lignes, "total": round(sum(l["total"] for l in lignes), 2), "ancien_total": float(d.get("price_gross") or 0),
                    "_d": d, "_q0": q0})
    # Nuits a facturer qui ne sont pas (ou plus) dans Amenitiz : ajoutees a la main sur la page 115 / Departement (regle d'Ivo 12/12/2026 :
    # « il faut guerir » - aucune nuit prise en charge ne doit echapper a la facture). Modele = la facture du lot avec le plus de lignes.
    for x in extras():
        if x.get("org") != cat or not x.get("du") or not x.get("au"): continue
        du, au = date.fromisoformat(x["du"]), date.fromisoformat(x["au"])
        if not (debut <= du <= fin): continue
        mod = max((o for o in out if o.get("_d")), key=lambda o: len(o["_d"].get("positions") or []), default=None)
        if not mod: out.append({"modele": "?", "erreur": f"nuit ajoutée ({x['nom']}) : pas de facture modèle"}); continue
        n = (au - du).days; lignes = []
        for p in mod["_d"].get("positions") or []:
            if not x.get("pension") and re.search(r"repas|d[ée]jeuner|d[îi]ner", p.get("name") or "", re.I) and not re.search(r"petit", p.get("name") or "", re.I): continue
            q = round(float(p.get("quantity") or 0) / mod["_q0"] * n, 2); px = prix_periode(float(p.get("price_gross") or 0), du)
            lignes.append({"nom": p.get("name"), "detail": (f"Chambre {x['chambre']} - {x['nom']}" if (p.get("name") or "").lower().startswith("chambre") else p.get("description")),
                           "quantite": q, "prix_ttc": px, "tva": p.get("tax"), "total": round(q * px, 2)})
        out.append({"modele": mod["modele"] + " (nuit ajoutée)", "chambre": f"Chambre {x['chambre']}", "personne": x["nom"], "nuits": n,
                    "lignes": lignes, "total": round(sum(l["total"] for l in lignes), 2), "ajout": True,
                    "jours": [str(du + timedelta(days=i)) for i in range(n)]})
    if cat == "115":
        try: out = clients_selon_pec(out, debut, fin)
        except Exception as x: out.append({"modele": "?", "erreur": f"clients selon les prises en charge : {x}"})
        try: repas_selon_pec(out, debut, fin)
        except Exception as x: out.append({"modele": "?", "erreur": f"repas selon les prises en charge : {x}"})
    for o in out:
        # pour la facturation automatique (facturation115.py) : nuits exactes et titre de la facture modele
        if o.get("_jours"): o["jours"] = sorted(str(j) for j in o["_jours"])
        elif o.get("total") and o.get("nuits") and not o.get("jours"): o["jours"] = [str(debut + timedelta(days=i)) for i in range(int(o["nuits"]))]
        if o.get("_d") and o["_d"].get("title"): o["titre_modele"] = o["_d"]["title"]
        for k in ("_d", "_q0", "_jours", "_mots"): o.pop(k, None)
    return debut, fin, out

# ---------- Repas du 115 : d'apres les PRISES EN CHARGE (cases cochees) et les regles speciales (regle d'Ivo 12/12/2026) ----------
REGLES_REPAS = os.path.join(DATA, "regles-repas.json")
def regles_repas(): return lire(REGLES_REPAS, [])
REGIMES = {"sans_pdj": (0, 0), "avec_pdj": (0, 1), "pension_complete": (2, 1)}
NOMS_REGIME = {"sans_pdj": "sans petit déjeuner", "avec_pdj": "avec petit déjeuner", "pension_complete": "pension complète"}

def _norm(s):
    import unicodedata
    return re.sub(r"[^A-Z ]", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper())

def fiches_115():
    """{NOM: [(date debut, recu, regime, fichier)]} lus dans les fiches de prise en charge du 115."""
    import pec as P
    out = {}
    for e in P.lire(P.chemin("emails.json"), []):
        if e.get("organisme") != "115": continue
        for f in e.get("fiches", []):
            if not f.get("repas_coche") or not f.get("personnes"): continue
            try: j_, m_, a_ = f.get("du", "").split("/"); du = date(int(a_), int(m_), int(j_))
            except Exception: du = date.fromisoformat(e["quand"][:10])
            nom = _norm(f["personnes"][0]["nom"]).strip()
            if nom: out.setdefault(nom, []).append((du, e["quand"], f["repas_coche"], f.get("fichier", "")))
    return out

def regime_jour(noms, jour, fiches, regles):
    for r in regles:
        mots = _norm(r.get("nom")).split()
        if mots and mots[0] in noms and r.get("du", "") <= jour.isoformat() <= r.get("au", ""):
            return (int(r.get("repas", 0)), 1 if r.get("pdj") else 0), "règle spéciale : " + (r.get("note") or r.get("nom", ""))
    best = None
    for nom, liste in fiches.items():
        if not all(m in noms for m in nom.split()): continue
        for du, recu, reg, fic in liste:
            if du <= jour and (best is None or (recu, du) > (best[1], best[0])): best = (du, recu, reg, fic)
    if best: return REGIMES[best[2]], f"prise en charge 115 du {best[1][8:10]}/{best[1][5:7]} : {NOMS_REGIME[best[2]]}"
    return None, ""

CHAMBRES_FIXEES = os.path.join(DATA, "chambres-fixees.json")  # {nom: chambre} donne par Ivo pour un client deja parti

def sejours_115(debut, fin):
    """Nuits prises en charge par le 115 sur la periode, personne par personne, d'apres les FICHES du 115
    (du / au, « jusqu'a nouvel ordre »), les regles speciales, les annulations / sorties, et les clients
    presents sans fiche (clients fixes) d'apres notre page Accueil. Regle d'Ivo 12/12/2026."""
    import pec as P
    mails = P.lire(P.chemin("emails.json"), [])
    lend = fin + timedelta(days=1)
    pers = {}
    def nuits(du, au):
        s, j = set(), max(du, debut)
        while j < min(au, lend): s.add(j); j += timedelta(days=1)
        return s
    for e in mails:
        if e.get("organisme") != "115": continue
        for f in e.get("fiches", []):
            if not f.get("personnes"): continue
            du, au = P.jour(f.get("du", "")), P.jour(f.get("au", ""))
            if du and not au and f.get("nouvel_ordre"): au = lend
            if not du or not au or au <= du: continue  # date fausse du 115 (ex. « du 29/12 au 03/12 ») : les regles speciales s'en chargent
            p0 = f["personnes"][0]; cle = _norm(p0["nom"]).strip()
            def age(x):
                a = (x.get("age") or "").replace(",", ".").split(".")[0]
                return int(a) if a.isdigit() else 99
            x = pers.setdefault(cle, {"nom": p0["nom"], "prenom": p0.get("prenom", ""), "mots": P.mots(p0["nom"]), "nuits": set(), "dernier": ""})
            x["nuits"] |= nuits(du, au); x["dernier"] = max(x["dernier"], e["quand"])
            x["personnes"] = len(f["personnes"]); x["adultes"] = max(1, sum(1 for y in f["personnes"] if age(y) >= 18))
    for r in regles_repas():  # regles speciales : les nuits de la regle sont prises en charge
        m = P.mots(r.get("nom"))
        for x in pers.values():
            if m and x["mots"] & m: x["nuits"] |= nuits(date.fromisoformat(r["du"]), date.fromisoformat(r["au"]) + timedelta(days=1))
    # annulations et sorties plus recentes que la derniere fiche : plus de nuits a partir de cette date
    coupe = {}
    for e in mails:
        if e.get("organisme") != "115": continue
        t = P.norm(e["objet"] + " " + e["texte"][:1500])
        if not (e.get("arret") or re.search(r"\best annulee?s?\b|\bannulation\b|reservation annulee", t)): continue
        m = re.search(r"en date du (\d\d/\d\d/\d{2,4})", t)
        d = None
        if m:
            s = m.group(1); s = s[:6] + "20" + s[6:] if len(s) == 8 else s
            d = P.jour(s)
        d = d or date.fromisoformat(e["quand"][:10])
        for n in P.noms_du_texte(e): coupe.setdefault(n, []).append((e["quand"], d))
    for x in pers.values():
        for n in x["mots"]:
            for quand, d in coupe.get(n, []):
                if quand > x["dernier"]: x["nuits"] = {j for j in x["nuits"] if j < d}
    # 29/12/2026 (Ivo) : client qu'Ivo a dit parti (ordre « depart ») -> plus de nuits a partir de ce jour, sauf e-mail 115 plus recent
    partis = P.partis_par_ivo()
    for x in pers.values():
        ds = [d for d in (partis.get(m) for m in x["mots"]) if d and x["dernier"][:10] < d]
        if ds: x["nuits"] = {j for j in x["nuits"] if str(j) < min(ds)}
    # clients 115 presents sur notre page Accueil sans aucune fiche (clients fixes)
    presents, _ = P.clients()
    for c in presents:
        if c.get("organisme") != "115" or any(set(c["mots"]) & x["mots"] for x in pers.values()): continue
        dep = P.jour(c.get("depart") or "") or lend
        pers["*" + c.get("nom", "")] = {"nom": c.get("nom", ""), "prenom": "", "mots": set(c["mots"]), "nuits": nuits(debut, dep), "dernier": "",
                                        "personnes": 1, "adultes": 1, "chambre": c.get("chambre", ""), "sans_fiche": True}
    fixees = lire(CHAMBRES_FIXEES, {})
    for x in pers.values():
        f = next((v for k, v in fixees.items() if P.mots(k) & x["mots"]), None)
        if f: x["chambre"] = f
        if not x.get("chambre"):
            c = next((c for c in presents if set(c["mots"]) & x["mots"]), None)
            if c: x["chambre"] = c.get("chambre", "")
            else:
                cr = next((c for c in P.lire(P.chemin("crees.json"), [])[::-1] if P.mots(c.get("nom", "")) & x["mots"] and c.get("chambre")), None)
                x["chambre"] = str(cr["chambre"]) if cr else ""
    return pers

def clients_selon_pec(out, debut, fin):
    """Garde, enleve ou ajoute les factures 115 selon les prises en charge (et plus selon l'ancienne facture seule)."""
    pers = sejours_115(debut, fin)
    pris, garde, prix = set(), [], {}
    for o in out:
        d = o.get("_d")
        if not d: garde.append(o); continue
        for l in o["lignes"]:
            n = (l.get("nom") or "").lower()
            k = "chambre" if n.startswith("chambre") else "pdj" if "petit" in n else "taxe" if "taxe" in n else "repas" if re.search(r"repas|d[ée]jeuner|d[îi]ner", n) else None
            if k and k not in prix: prix[k] = (l["nom"], l["prix_ttc"], l.get("tva"))
        import pec as P
        motsf = P.mots(json.dumps([d.get("description"), d.get("title"), [x.get("description") for x in d.get("positions") or []]], ensure_ascii=False))
        x = next((x for k, x in pers.items() if x["mots"] & motsf and k not in pris), None)
        if not x:
            o["retire"] = "plus aucune prise en charge du 115 sur la période et pas présent sur notre page Accueil"
            garde.append({"modele": o["modele"], "chambre": o.get("chambre"), "personne": o.get("personne"), "nuits": 0, "lignes": [], "total": 0,
                          "repas_selon": "❌ retiré : " + o["retire"]}); continue
        cle = next(k for k, v in pers.items() if v is x); pris.add(cle)
        n = len(x["nuits"])
        if n == 0:
            garde.append({"modele": o["modele"], "chambre": o.get("chambre"), "personne": o.get("personne"), "nuits": 0, "lignes": [], "total": 0,
                          "repas_selon": "❌ retiré : aucune nuit prise en charge sur la période (annulé ou parti)"}); continue
        if n != o["nuits"]:
            for l in o["lignes"]:
                l["quantite"] = round(l["quantite"] / o["nuits"] * n, 2); l["total"] = round(l["quantite"] * l["prix_ttc"], 2)
            o["nuits"] = n; o["total"] = round(sum(l["total"] for l in o["lignes"]), 2)
        # 02/01/2027 : client demenage depuis la derniere facture (ex. 166 -> 155) -> la facture porte sa chambre d'aujourd'hui
        vraie = re.match(r"\s*(\d{3})(?!\d)", str(x.get("chambre") or "")); avant = re.search(r"(?<!\d)(\d{3})(?!\d)", o.get("chambre") or "")
        if vraie and avant and vraie[1] != avant[1]:
            for l in o["lignes"]:
                if (l.get("nom") or "").lower().startswith("chambre"): l["nom"] = f"Chambre N° {vraie[1]}"
            o["chambre"] = f"Chambre N° {vraie[1]}"
        o["_jours"] = x["nuits"]; garde.append(o)
    # personnes prises en charge sans facture modele (nouvelles) : facture faite de zero
    for k, x in pers.items():
        if k in pris or not x["nuits"] or x.get("sans_fiche"): continue
        n = len(x["nuits"]); ch = x.get("chambre") or "?"
        c = prix.get("chambre", ("Chambre", 48.30, 10)); pd = prix.get("pdj", ("Petit déjeuner", 7.20, 10)); tx = prix.get("taxe", ("Taxe de séjour", 0.78, "disabled"))
        lignes = [{"nom": f"Chambre N° {ch}", "detail": f"{x['nom']} {x['prenom']}", "quantite": n, "prix_ttc": prix_periode(c[1], debut), "tva": c[2]},
                  {"nom": pd[0], "detail": "", "quantite": n * x["personnes"], "prix_ttc": prix_periode(pd[1], debut), "tva": pd[2]},
                  {"nom": tx[0], "detail": "", "quantite": n * x["adultes"], "prix_ttc": tx[1], "tva": tx[2]}]
        for l in lignes: l["total"] = round(l["quantite"] * l["prix_ttc"], 2)
        garde.append({"modele": "nouvelle prise en charge", "chambre": f"Chambre N° {ch}" + ("" if x.get("chambre") else " (chambre à vérifier)"), "personne": f"{x['nom']} {x['prenom']}",
                      "nuits": n, "lignes": lignes, "total": round(sum(l["total"] for l in lignes), 2), "ajout": True,
                      "_d": {"description": f"{x['nom']} {x['prenom']}"}, "_q0": n, "_jours": x["nuits"]})
    return garde

def repas_selon_pec(out, debut, fin):
    fiches, regles = fiches_115(), regles_repas()
    for o in out:
        d = o.get("_d")
        if not d: continue
        noms = " " + _norm(json.dumps([d.get("description"), d.get("title"), d.get("buyer_name"), [p.get("name") for p in d.get("positions") or []],
                                       [p.get("description") for p in d.get("positions") or []]], ensure_ascii=False)) + " "
        noms_mots = set(noms.split())
        cles = [n for n in fiches if n and all(m in noms_mots for m in n.split())]
        connus = " ".join(cles) + " " + " ".join(m for m in noms_mots if len(m) > 2)
        jours, raisons = [], []
        for j in sorted(o.get("_jours") or [debut + timedelta(days=i) for i in range((fin - debut).days + 1)]):
            reg, pourquoi = regime_jour(set(connus.split()), j, {k: fiches[k] for k in cles}, regles)
            jours.append(reg)
            if pourquoi and pourquoi not in raisons: raisons.append(pourquoi)
        if not any(jours): continue  # aucune prise en charge lue pour cette personne : on garde la facture modele
        lignes = o["lignes"]; q0 = o.get("_q0") or 1
        lp = next((l for l in lignes if re.search(r"petit", l["nom"] or "", re.I)), None)
        lr = next((l for l in lignes if re.search(r"repas|d[ée]jeuner|d[îi]ner", l["nom"] or "", re.I) and not re.search(r"petit", l["nom"] or "", re.I)), None)
        pers = round(lp["quantite"] / o["nuits"]) if lp and o["nuits"] else 1
        pers = max(pers, 1)
        nb_pdj = sum((r[1] if r else (1 if lp else 0)) for r in jours) * pers
        nb_repas = sum((r[0] if r else ((lr["quantite"] / o["nuits"]) / pers if lr else 0)) for r in jours) * pers
        nb_repas = round(nb_repas)
        if lp: lp["quantite"] = nb_pdj
        elif nb_pdj: lp = {"nom": "Petit déjeuner", "detail": "", "quantite": nb_pdj, "prix_ttc": prix_periode(7.20, debut), "tva": 10}; lignes.append(lp)
        if lr: lr["quantite"] = nb_repas
        elif nb_repas: lr = {"nom": "Repas Adulte", "detail": "", "quantite": nb_repas, "prix_ttc": prix_periode(10.90, debut), "tva": 10}; lignes.append(lr)
        for l in lignes: l["total"] = round(l["quantite"] * l["prix_ttc"], 2)
        o["lignes"] = [l for l in lignes if l["quantite"]]
        o["total"] = round(sum(l["total"] for l in o["lignes"]), 2)
        o["repas_selon"] = " / ".join(raisons)

EXTRAS = os.path.join(DATA, "facturation-extras.json")
def extras(): return lire(EXTRAS, [])

ECHEANCES = os.path.join(DATA, "echeances.json")

def avancer(d, rep):
    if rep in ("mensuel", "fin_mois"):
        m = d.month % 12 + 1; a = d.year + (d.month == 12)
        der = calendar.monthrange(a, m)[1]
        return date(a, m, der if rep == "fin_mois" else min(d.day, der))
    if rep == "trimestriel":
        x = d
        for _ in range(3): x = avancer(x, "mensuel")
        return x
    if rep == "annuel":
        try: return d.replace(year=d.year + 1)
        except ValueError: return d.replace(year=d.year + 1, day=28)
    return None

def echeances():
    return sorted(lire(ECHEANCES, []), key=lambda e: e.get("date", ""))

def numero_fr(n):
    n = "".join(c for c in str(n) if c.isdigit() or c == "+")
    if n.startswith("+330"): n = "+33" + n[4:]
    if n.startswith("0") and len(n) == 10: n = "+33" + n[1:]
    return n

class _SmsRedirection(urllib.request.HTTPRedirectHandler):
    """Si SMS Gateway renvoie vers une autre adresse, garder le mot de passe (urllib l'enleve sinon) et rester en POST."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not urllib.parse.urlsplit(newurl).hostname.endswith("sms-gate.app"): return None
        return urllib.request.Request(newurl, data=req.data, method=req.get_method(), headers=dict(req.header_items()))
_sms_ouvreur = urllib.request.build_opener(_SmsRedirection())

def sms_nettoyer(v):
    """Enleve ce qui a pu etre copie avec le code : espaces, retours a la ligne, etiquette « Username: »/« Password: »."""
    import unicodedata
    v = "".join(c for c in str(v or "") if unicodedata.category(c) not in ("Cf", "Cc", "Zs", "Zl", "Zp") or c == " ")
    v = unicodedata.normalize("NFKC", v).strip()
    v = re.sub(r"^(username|password|user|login|identifiant|mot de passe)\s*[:=]?\s*", "", v, flags=re.I)
    return re.sub(r"\s+", "", v)

def sms_diagnostic(r):
    """Description des codes enregistres SANS les montrer (pour trouver une erreur de recopie)."""
    def d(v, debut=True):
        brut = str(v or ""); n = sms_nettoyer(brut)
        if not n: return "vide"
        genre = []
        if re.search(r"[A-Z]", n): genre.append("majuscules")
        if re.search(r"[a-z]", n): genre.append("minuscules")
        if re.search(r"[0-9]", n): genre.append("chiffres")
        import unicodedata
        for c in n:
            if not re.match(r"[A-Za-z0-9]", c):
                nomc = {"-": "un tiret", "_": "un trait bas", ".": "un point"}.get(c) or ("signe " + unicodedata.name(c, "inconnu").lower())
                if nomc not in genre: genre.append(nomc)
        brut_inv = [unicodedata.name(c, hex(ord(c))).lower() for c in brut if unicodedata.category(c) in ("Cf", "Cc", "Zs") and c != " "]
        if brut_inv: genre.append("caractères invisibles retirés : " + ", ".join(sorted(set(brut_inv))))
        net = "" if brut == n else " (nettoyé : il y avait des espaces ou du texte en trop)"
        deb = f"commence par « {html.escape(n[:1])} », " if debut else ""
        return f"{len(n)} caractères, {deb}{', '.join(genre)}{net}"
    return f"Identifiant : {d(r.get('sms_login'))}<br>Mot de passe : {d(r.get('sms_mdp'), False)}"

def envoyer_httpsms(r, num, texte):
    """SMS envoye par l'application httpSMS du telephone de l'hotel (cle API httpsms.com, gratuit jusqu'a 200 SMS/mois)."""
    de = numero_fr(r.get("httpsms_de") or "")
    if len(de) < 11: raise RuntimeError("numéro du téléphone de l'hôtel manquant (Réglages, case 3 bis)")
    corps = json.dumps({"content": texte, "from": de, "to": num, "encrypted": False}).encode()
    req = urllib.request.Request("https://api.httpsms.com/v1/messages/send", data=corps, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "x-api-key": sms_nettoyer(r["httpsms_cle"]), "User-Agent": "Mozilla/5.0 (Projet2027; La Rocade)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as h: return json.load(h)
    except urllib.error.HTTPError as e:
        try: detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception: detail = ""
        if e.code == 401: raise RuntimeError("clé httpSMS refusée " + detail)
        raise RuntimeError(f"httpSMS a répondu {e.code} {detail}")

def etat_httpsms(r, contact="+33660898417", n=5):
    """Derniers SMS vus par httpSMS (etat + raison d'echec), pour la page SMS et le controle."""
    de = numero_fr(r.get("httpsms_de") or "")
    q = urllib.parse.urlencode({"owner": de, "contact": numero_fr(contact), "limit": n, "skip": 0})
    req = urllib.request.Request("https://api.httpsms.com/v1/messages?" + q, headers={"Accept": "application/json",
            "x-api-key": sms_nettoyer(r.get("httpsms_cle")), "User-Agent": "Mozilla/5.0 (Projet2027; La Rocade)"})
    with urllib.request.urlopen(req, timeout=30) as h: return json.load(h).get("data") or []

def etat_telephone_httpsms(r):
    req = urllib.request.Request("https://api.httpsms.com/v1/phones?limit=10&skip=0", headers={"Accept": "application/json",
            "x-api-key": sms_nettoyer(r.get("httpsms_cle")), "User-Agent": "Mozilla/5.0 (Projet2027; La Rocade)"})
    with urllib.request.urlopen(req, timeout=30) as h: return json.load(h).get("data") or []

def envoyer_sms(r, numero, texte):
    """SMS : par httpSMS si sa cle est enregistree, sinon par SMS Gateway (mode Cloud)."""
    import base64
    if r.get("httpsms_cle"):
        num = numero_fr(numero)
        if len(num) < 11 or not texte: raise RuntimeError("numéro ou message vide")
        return envoyer_httpsms(r, num, texte)
    if not (r.get("sms_login") and r.get("sms_mdp")): raise RuntimeError("application SMS Gateway pas encore reliée (Réglages, case 3)")
    num = numero_fr(numero)
    if len(num) < 11 or not texte: raise RuntimeError("numéro ou message vide")
    login, mdp = sms_nettoyer(r['sms_login']), sms_nettoyer(r['sms_mdp'])
    auth = base64.b64encode(f"{login}:{mdp}".encode()).decode()
    corps = json.dumps({"textMessage": {"text": texte}, "phoneNumbers": [num]}).encode()
    derniere = None
    for chemin in ("/3rdparty/v1/messages", "/3rdparty/v1/message"):
        req = urllib.request.Request("https://api.sms-gate.app" + chemin, data=corps, method="POST",
                                     headers={"Content-Type": "application/json", "Accept": "application/json", "Authorization": "Basic " + auth,
                                              "User-Agent": "Mozilla/5.0 (Projet2027; La Rocade) SMSGateClient/1.0"})
        try:
            with _sms_ouvreur.open(req, timeout=30) as h: return json.load(h)
        except urllib.error.HTTPError as e:
            derniere = e
            if e.code == 401:
                try: detail = e.read().decode("utf-8", "ignore")[:120]
                except Exception: detail = ""
                raise RuntimeError(f"identifiant ou mot de passe SMS Gateway refusé {detail} (adresse : {e.geturl()})")
            if e.code != 404:
                try: detail = e.read().decode("utf-8", "ignore")[:150]
                except Exception: detail = ""
                raise RuntimeError(f"SMS Gateway a répondu {e.code} {detail}".strip())
    raise RuntimeError(f"SMS Gateway introuvable ({derniere})")

class App(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def envoyer(self, code, contenu, type_="text/html; charset=utf-8", entetes=()):
        b = contenu.encode() if isinstance(contenu, str) else contenu
        self.send_response(code); self.send_header("Content-Type", type_); self.send_header("Cache-Control", "no-store")
        for k, v in entetes: self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def aller(self, ou, entetes=()): self.envoyer(303, "", entetes=(("Location", ou),) + tuple(entetes))

    def session(self):
        for c in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = c.strip().partition("=")
            if k == "p27" and v in lire(SESSIONS, {}): return v
        return None

    def formulaire(self):
        n = int(self.headers.get("Content-Length") or 0)
        return {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(min(n, 100000)).decode()).items()}

    def ip(self): return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")

    def route(self, m):
        ch = urllib.parse.urlparse(self.path).path
        if (self.headers.get("Host") or "").startswith("menu."): return self.route_menu(m, ch)
        if (self.headers.get("Host") or "").startswith("rocade."): return __import__("site_rocade").reponse(self, m, ch)
        if ch == "/sante":
            # Etat public resume (aucune donnee client) : pour le controle de Claude tous les 15 jours.
            e = lire(os.path.join(DATA, "etat.json"), {}); t = lire(os.path.join(DATA, "taches.json"), {})
            pe = lire(os.path.join(DATA, "pec", "etat.json"), {}); ce = lire(os.path.join(DATA, "collecte-etat.json"), {})
            pa = lire(os.path.join(DATA, "partage-etat.json"), {})
            ac = lire(os.path.join(DATA, "accueil-etat.json"), {})
            ch_e = lire(os.path.join(DATA, "chambres", "etat.json"), {}); ch_r = lire(os.path.join(DATA, "chambres", "robot.json"), {})
            rc = lire(os.path.join(DATA, "pec", "robots-contact.json"), {})
            chs = {"quand": ch_e.get("quand"), "reservations": ch_e.get("nb"), "ordres_planning": len(ch_e.get("ordres", [])), "ecrits": len(ch_e.get("ecrits", [])), "plusieurs_chambres": ch_e.get("multi"),
                   "robot": [{"quand": v.get("quand"), "ok": v.get("ok"), "info": v.get("info", "")[:60], "essais": v.get("essais")} for v in list(ch_r.values())[-5:]],
                   "robots_vus": {k: time.strftime("%d/%m %H:%M", time.localtime(v)) for k, v in rc.items()}}
            try:
                import chambres as C; chs["ordres_claude"] = C.etat_ordres()
            except Exception as x: chs["ordres_claude"] = str(x)[:80]
            cc = lire(os.path.join(DATA, "codes-chambres.json"), {})
            chs["codes_portes"] = {"fait_le": cc.get("fait_le"), "robot": (cc.get("robot") or {}).get("etat"), "journal": (cc.get("robot") or {}).get("journal", [])[-3:],
                                   "ordre_en_attente": (lire(os.path.join(DATA, "codes-ordre.json"), {}).get("en_attente") or {}).get("id")}
            return self.envoyer(200, json.dumps({"ok": True, "factures_controle": __import__("controle_factures").etat(), "vente_directe": __import__("vente_directe").etat(), "wubook": __import__("wubook").etat(), "resa_ivo": __import__("resa_ivo").etat(),"site_rocade": __import__("site_rocade").ETAT, "vente": __import__("vente").etat(), "channex": __import__("passerelle").etat(lire(REGLAGES, {})), "paiement_qonto": __import__("paiement_qonto").etat(), "gmail_chrome": lire(os.path.join(DATA, "gmail-chrome-etat.json"), {}), "chambres": chs, "partage": pa, "accueil": ac, "controle": e.get("date"), "collecteur": {"quand": ce.get("quand"), "boites": ce.get("boites"), "en_erreur": ce.get("en_erreur"), "domaines_en_erreur": [a.split("@")[-1] for a in ce.get("adresses_en_erreur", [])], "erreurs": [e[:60] for e in ce.get("erreurs", [])]}, "pec": {"controle": pe.get("controle"), "dates_a_changer": len(pe.get("actions", [])), "points": len(pe.get("problemes", [])), "departs_claude": lire(os.path.join(DATA, "pec", "departs-claude.json"), {})}, "problemes": e.get("problemes", []), "version": e.get("version"), "gmx": __import__("gmx").etat(lire(REGLAGES, {})), "recherche_gmx": __import__("recherche_gmx").etat(), "fichier_pamiers": __import__("recherche_fichier").etat(),
                                                 "imprimantes_metairie": __import__("impressions").resume(), "restaurant_demo": __import__("restaurant").etat_demo(), "sms_clients": __import__("sms_auto").resume(), "lien_pages": __import__("partage_pages").resume(),
                                                 "taches": {k: {"dernier": v.get("dernier"), "ok": v.get("ok"), "mode": v.get("mode"), **({"erreur": str(v.get("resultat") or "")[:120]} if v.get("ok") is False else {})} for k, v in t.items()}},
                                                ensure_ascii=False), "application/json; charset=utf-8")
        if ch.startswith("/bras/"): return self.route_bras(ch)
        if ch.startswith("/api/pont/"): return self.route_pont(m, ch)
        if ch.startswith("/api/imprimante/"): return self.route_imprimante(m, ch)
        if ch == "/api/page/echange" and m == "POST": return self.route_page_echange()
        if ch.startswith("/api/amz/"): return self.route_amz(m, ch)
        if ch == "/api/wubook/avis" and m == "POST":   # 01/01/2027 : WuBook dit qu'une reservation est arrivee ; reponse tout de suite, travail ensuite
            import wubook
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}; q.update({k: v[0] for k, v in urllib.parse.parse_qs(self.corps_brut(5000).decode("utf-8", "replace")).items() if k in ("rcode", "lcode")})
            return self.envoyer(200 if wubook.avis(q) else 403, "ok", "text/plain")
        r = lire(REGLAGES, {})
        if ch == "/entrer": return self.entrer(m, r)
        if not self.session(): return self.aller("/entrer")
        if ch == "/" or ch == "/index.html":
            with open(os.path.join(PAGES, "index.html"), "rb") as h: return self.envoyer(200, h.read())
        if ch == "/etat/etat.json":
            try:
                with open(os.path.join(DATA, "etat.json"), "rb") as h: return self.envoyer(200, h.read(), "application/json")
            except Exception: return self.envoyer(404, "{}", "application/json")
        if ch == "/reglages": return self.page_reglages(m)
        if ch == "/secretaire": return self.page_secretaire(m)
        if ch == "/restaurant": return self.page_restaurant(m)
        if ch == "/commandes-stock.json":
            import restaurant as R
            return self.envoyer(200, json.dumps(R.lire(R.chemin("demo-stock.json"), {}).get("reste", {}), ensure_ascii=False), "application/json; charset=utf-8")
        if ch in ("/commandes", "/commandes.json"):
            import restaurant as R
            if m == "POST":
                f = self.formulaire(); R.marquer_fait(f.get("numero") or "", f.get("fait")); return self.envoyer(200, "{}", "application/json")
            if ch.endswith(".json"): return self.envoyer(200, json.dumps(R.direct(), ensure_ascii=False), "application/json; charset=utf-8")
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "commandes.html"), "rb") as h: return self.envoyer(200, h.read())
        if ch in ("/carte", "/menu.json", "/api/admin/menu", "/api/admin/stock"): return self.route_carte(m, ch)
        if ch == "/tarifs": return self.page_tarifs(m, r)
        if ch in ("/paiement", "/paiement/retour"): return self.page_paiement(m, r, ch.endswith("/retour"))
        if ch == "/wubook": return self.page_wubook(m)
        if ch == "/gerer":
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gerer.html"), "rb") as h: return self.envoyer(200, h.read())
        if ch == "/gerer.json": return self.gerer(m)
        if ch == "/taches": return self.page_taches(m)
        if ch == "/coeur": return self.page_coeur()
        if ch == "/pec": return self.page_pec(m)
        if ch == "/prospection": return self.page_prospection(m)
        if ch == "/collecteur": return self.page_collecteur()
        if ch == "/sms": return self.page_sms(m)
        if ch == "/lmexplore":
            t = lire(os.path.join(DATA, "bras-rapports", "LMEXPLORE.json"), None)
            return self.envoyer(200, json.dumps(t, ensure_ascii=False, indent=1) if t else "pas encore recu", "text/plain; charset=utf-8")
        if ch == "/relances": return self.page_relances(m)
        if ch == "/api/echeances":
            if m == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                nouv = json.loads(self.rfile.read(min(n, 500000)).decode())
                liste = lire(ECHEANCES, [])
                cles = {(e["date"], e["titre"]) for e in liste}
                for e in nouv:
                    if (e["date"], e["titre"]) not in cles:
                        e.setdefault("id", secrets.token_hex(4)); liste.append(e)
                ecrire(ECHEANCES, liste)
            return self.envoyer(200, json.dumps(echeances(), ensure_ascii=False, indent=1), "application/json; charset=utf-8")
        if ch == "/factures": return self.page_factures()
        if ch == "/factures/brut": return self.page_brut()
        if ch == "/api/factures": return self.api_factures()
        if ch == "/api/prevision":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); cat = q.get("cat", ["115"])[0]
            try: d, fn, l = prevision(cat); return self.envoyer(200, json.dumps({"debut": str(d), "fin": str(fn), "factures": l}, ensure_ascii=False, indent=1), "application/json; charset=utf-8")
            except Exception as e: return self.envoyer(200, json.dumps({"erreur": str(e)}), "application/json")
        self.envoyer(404, page("Page introuvable", "<div class=carte>Cette page n'existe pas.</div>"))

    def entrer(self, m, r):
        premier = "code_hash" not in r
        msg = ""
        if m == "POST":
            ip = self.ip(); n, depuis = ESSAIS.get(ip, [0, time.time()])
            if n >= 8 and time.time() - depuis < 900:
                msg = "<p class=ko>Trop d'essais. Réessayez dans 15 minutes.</p>"
            else:
                f = self.formulaire(); code = (f.get("code") or "").strip()
                if premier:
                    if len(code) == 6 and code.isdigit() and code == (f.get("code2") or "").strip():
                        sel = secrets.token_hex(16); r.update(code_hash=hacher(code, sel), code_sel=sel); ecrire(REGLAGES, r)
                        return self.ouvrir_session()
                    msg = "<p class=ko>Il faut 6 chiffres, tapés deux fois pareil.</p>"
                elif hmac.compare_digest(hacher(code, r["code_sel"]), r["code_hash"]):
                    ESSAIS.pop(ip, None); return self.ouvrir_session()
                else:
                    ESSAIS[ip] = [n + 1, depuis if n else time.time()]
                    msg = "<p class=ko>Code faux.</p>"
        if premier:
            corps = f'<div class=carte><p>Première visite : choisissez votre <b>code à 6 chiffres</b>. Il protégera vos factures. Notez-le bien.</p>{msg}<form method=post><label>Votre code</label><input name=code inputmode=numeric maxlength=6 autocomplete=off><label>Retapez le code</label><input name=code2 inputmode=numeric maxlength=6 autocomplete=off><button class="gros vert">Enregistrer mon code</button></form></div>'
        else:
            corps = f'<div class=carte>{msg}<form method=post><label>Code à 6 chiffres</label><input name=code type=password inputmode=numeric maxlength=6 autofocus><button class="gros vert">Entrer</button></form><p><small>L\'appareil s\'en souviendra ensuite.</small></p></div>'
        self.envoyer(200, page("Projet 2027", corps, False))

    def ouvrir_session(self):
        s = lire(SESSIONS, {}); jeton = secrets.token_urlsafe(32)
        s[jeton] = {"depuis": int(time.time()), "appareil": (self.headers.get("User-Agent") or "")[:120]}; ecrire(SESSIONS, s)
        self.aller("/", (("Set-Cookie", f"p27={jeton}; Max-Age=31536000; Path=/; HttpOnly; Secure; SameSite=Lax"),))

    def page_reglages(self, m):
        r = lire(REGLAGES, {}); tout = reglages(); msg = ""
        if m == "POST":
            f = self.formulaire(); refus = []
            for k in list(DEFAUTS) + list(SECRETS_CHAMPS):
                v = (f.get(k) or "").strip()
                if k == "autres_boites" and v:
                    # on AJOUTE (ou remplace) les boites collees, sans effacer les autres
                    boites = {}
                    for morceau in ((r.get(k) or "") + ";" + v.replace("\n", ";")).split(";"):
                        x = morceau.strip().split(None, 1)
                        if len(x) == 2 and "@" in x[0]:
                            a = x[0].lower(); boites[a] = x[1].replace(" ", "") if a.endswith(("@gmail.com", "@googlemail.com")) else x[1].strip()
                            if x[1].strip() in ("-", "\u2013", "\u2014"): boites.pop(a, None)  # « adresse - » = retirer la boite
                    r[k] = " ; ".join(f"{a} {c}" for a, c in boites.items())
                elif k in SECRETS_CHAMPS:
                    if not v: continue  # case laissee vide : le code deja enregistre est garde
                    if k == "gmail_code": v = v.replace(" ", "")
                    if any(c in v for c in MASQUES):
                        refus.append("❌ Code recopié avec des étoiles (caché) : pas enregistré, l'ancien code est gardé."); continue
                    if r.get(k) and v != r[k]:
                        dom = (f.get("vf_domaine") or "").strip() or tout["vf_domaine"]; adr = (f.get("gmail_adresse") or "").strip() or tout["gmail_adresse"]
                        if k == "vf_cle" and not test_vf(v, dom) and test_vf(r[k], dom):
                            refus.append("❌ Ce nouveau code VosFactures est refusé par VosFactures : l'ancien code, qui marche, est gardé."); continue
                        if k == "gmail_code" and not test_gmail(adr, v) and test_gmail(adr, r[k]):
                            refus.append("❌ Ce nouveau code Gmail est refusé par Gmail : l'ancien code, qui marche, est gardé."); continue
                    r[k] = v; coffre_garder(k, v)
                elif v: r[k] = v
            ecrire(REGLAGES, r); tout = reglages(); msg = "<p class=ok>✅ Enregistré.</p>" + "".join(f"<p class=ko>{x}</p>" for x in refus) + self.tests(tout)
        def champ(k, titre, aide=""):
            if k == "autres_boites":
                ad = [m.split()[0] for m in (tout.get(k) or "").split(";") if m.split()]
                etat = ("<span class=ok>✅ " + html.escape(", ".join(ad)) + "</span>") if ad else "<span class=ko>aucune pour l'instant</span>"
                return f'<label>{titre} — {etat}</label><input name={k} type=password autocomplete=off placeholder="adresse puis code"><small>{aide}</small>'
            if k in SECRETS_CHAMPS:
                etat = "<span class=ok>✅ déjà enregistré</span>" if tout.get(k) else "<span class=ko>pas encore</span>"
                return f'<label>{titre} — {etat}</label><input name={k} type=password autocomplete=off placeholder="coller ici"><small>{aide}</small>'
            return f'<label>{titre}</label><input name={k} value="{html.escape(tout.get(k, ""))}"><small>{aide}</small>'
        corps = f'''<div class=carte>{msg}<form method=post>
{champ("vf_cle", "1. Clé VosFactures", "VosFactures → Paramètres → Paramètres du compte → Intégration → Code d'autorisation API")}
<a class="gros gris" href="https://{html.escape(tout["vf_domaine"])}/account/integration" target=_blank>Ouvrir VosFactures à la bonne page</a>
{champ("gmail_code", "2. Code Gmail spécial (16 lettres)", "Créé sur myaccount.google.com/apppasswords avec le compte " + html.escape(tout["gmail_adresse"]))}
<a class="gros gris" href="https://myaccount.google.com/apppasswords" target=_blank>Ouvrir la page Google du code spécial</a>
{champ("sms_login", "3. SMS Gateway : identifiant (Username)", "Dans l'application SMS Gateway du téléphone : rubrique « Cloud server », ligne Username")}
{champ("sms_mdp", "3. SMS Gateway : mot de passe (Password)", "Même rubrique, ligne Password")}
{champ("httpsms_cle", "3 bis. httpSMS : clé (API Key)", "Sur httpsms.com, page Settings, ligne API Key. Si elle est remplie, les SMS partent par httpSMS.")}
{champ("httpsms_de", "3 bis. httpSMS : numéro de la carte SIM du téléphone de l'hôtel", "Exemple : 07 12 34 56 78")}
{champ("channex_cle", "6. Channex : clé (API Key), espace d'essai", "Sur staging.channex.io : menu du compte, API Keys. Elle relie le Cœur à Booking, Expedia, Agoda…")}
{champ("wifi_code", "3 ter. Code Wi-Fi de La Rocade (mis dans chaque SMS aux clients)", "Tout collé, en minuscules")}
{champ("autres_boites", "4. Autres boîtes Gmail à lire (secrétaire, Agoda…)", "Une boîte à la fois : l'adresse, un espace, puis le code (ou mot de passe). Exemple : maseho81170@gmail.com abcd efgh ijkl mnop — puis « Enregistrer ». Les boîtes déjà mises sont gardées. Pour RETIRER une boîte : l'adresse, un espace, puis un tiret « - ».")}
{champ("qonto_login", "5. Qonto : identifiant API (login)", "Qonto → Paramètres → Intégrations et partenariats → Clé API : ligne « Identifiant ». Lecture seule.")}
{champ("qonto_cle", "5. Qonto : clé secrète API", "Même page Qonto : ligne « Clé secrète ». Sert seulement à voir le compte. Pour faire payer les clients : page Paiement, bouton « Autoriser Qonto ».")}
<a class="gros gris" href="https://app.qonto.com/" target=_blank>Ouvrir Qonto</a>
{champ("gmail_adresse", "Adresse Gmail d'envoi")}
{champ("dest_115", "Destinataires factures 115")}
{champ("dest_cd", "Destinataire Conseil Départemental")}
{champ("cc_cd", "Copie Conseil Départemental")}
{champ("vf_domaine", "Adresse VosFactures")}
<button class="gros vert">Enregistrer et tester</button></form></div>'''
        self.envoyer(200, page("Réglages", corps))

    def page_tarifs(self, m, r):
        # 25/12/2026 : prix et disponibilites, passerelle Channex (hotel d'essai)
        import passerelle as P
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}; msg = ""
        if m == "POST":
            try: msg = P.action(self.formulaire(), r)
            except Exception as x: msg = "⚠️ " + str(x)[:300]
        self.envoyer(200, page("Prix et disponibilités", P.page(r, q, msg)))

    def gerer(self, m):
        # 29/12/2026 : « Mes prix », notre petit programme a la place d'Amenitiz (voir vente.py)
        import vente
        J = lambda c, v: self.envoyer(c, json.dumps(v, ensure_ascii=False), "application/json; charset=utf-8")
        if m != "POST" or not (self.headers.get("Content-Type") or "").startswith("application/json"): return J(405, {"erreur": "Demande inconnue"})
        try:
            d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 20000)))
            msg = "" if d.get("quoi") == "voir" else vente.action(d)
            return J(200, {"message": msg, "vue": vente.vue(d)})
        except vente.Refus as x: return J(400, {"erreur": str(x)})
        except Exception as x: return J(500, {"erreur": "Problème inattendu (" + type(x).__name__ + "). Rien n'a été changé."})

    def page_wubook(self, m):
        # 01/01/2027 : passerelle WuBook vers Booking, Expedia, Agoda (voir wubook.py)
        import wubook as W
        msg = ""
        if m == "POST":
            try: msg = W.action(self.formulaire())
            except W.Refus as x: msg = "⚠️ " + str(x)
            except Exception as x: msg = "⚠️ Problème inattendu : " + type(x).__name__
        self.envoyer(200, page("WuBook", W.page(msg)))

    def page_paiement(self, m, r, retour=False):
        # 28/12/2026 : paiement en ligne Qonto, essai seulement (voir paiement_qonto.py)
        import paiement_qonto as P
        msg = ""
        retour = retour and m == "GET"
        if m == "POST" or retour:
            try: msg = P.retour({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}, r) if retour else P.action(self.formulaire(), r)
            except P.Aller as x: return self.aller(str(x))
            except P.Refus as x: msg = "⚠️ " + str(x)
            except Exception as x: msg = "⚠️ Problème inattendu : " + type(x).__name__
            if retour: P.ETAT["dire"] = msg; return self.aller("/paiement")   # 01/01/2027 : sinon les boutons renvoyaient a la page de retour
        self.envoyer(200, page("Paiement en ligne", P.page(msg or P.ETAT.pop("dire", ""))))

    def route_menu(self, m, ch):
        # Site public du restaurant (QR codes des tables) : pas de code d'entree.
        import restaurant as R
        if ch == "/sante": return self.envoyer(200, "ok", "text/plain")
        # 25/12/2026 : demonstration (Seix) : meme carte, tickets imprimes au 1er etage de La Metairie, rien dans les vraies commandes
        if ch in ("/demo", "/demo/"):
            try: return self.envoyer(200, R.page_demo(), "text/html; charset=utf-8", (("Set-Cookie", "demo=1; Max-Age=3600; Path=/; Secure; SameSite=Lax"),))
            except Exception: return self.envoyer(503, "La carte arrive, réessayez dans une minute.", "text/plain; charset=utf-8")
        if ch == "/demo/qr": return self.envoyer(200, R.page_qr_demo(self.headers.get("Host") or "menu.200-234-73-222.sslip.io"), "text/html; charset=utf-8")
        if ch in ("/", "/index.html") or ch.startswith("/fonts"):
            f = "index.html" if ch in ("/", "/index.html") else ch.lstrip("/")
            if ".." in f: return self.envoyer(404, "")
            typ = {"css": "text/css", "woff2": "font/woff2"}.get(f.rsplit(".", 1)[-1], "text/html; charset=utf-8")
            try:
                with open(R.chemin(f), "rb") as h: return self.envoyer(200, h.read(), typ, (("Cache-Control", "public, max-age=3600"),) if "font" in typ else ())
            except Exception: return self.envoyer(503, "La carte arrive, réessayez dans une minute.", "text/plain; charset=utf-8")
        demo = self.headers.get("X-Demo") == "1" or re.search(r"(^|;\s*)demo=1(;|$)", self.headers.get("Cookie") or "") is not None or "/demo" in urllib.parse.urlparse(self.headers.get("Referer") or "").path
        if ch == "/menu.json" and demo: return self.envoyer(200, R.carte_demo(), "application/json; charset=utf-8")
        if ch == "/api/epuises" and demo: return self.envoyer(200, json.dumps(R.epuises_demo()), "application/json")
        if ch == "/menu.json":
            with open(R.chemin("menu.json"), "rb") as h: return self.envoyer(200, h.read(), "application/json; charset=utf-8")
        if ch == "/api/epuises": return self.envoyer(200, json.dumps(R.lire(R.chemin("epuises.json"), [])), "application/json")
        if ch == "/api/info":
            return self.envoyer(200, json.dumps({"restaurant": "Restaurant - Hôtel La Rocade", "tables": 20, "url": "https://" + (self.headers.get("Host") or "")}), "application/json; charset=utf-8")
        if ch == "/api/order" and m == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            # le choix de la table (tablette) peut quitter /demo : le temoin « demo » (1 h) garde la commande hors de Pamiers
            try:
                corps = json.loads(self.rfile.read(min(n, 100000)).decode())
                c = R.commande_demo(corps) if demo else R.nouvelle_commande(corps)
                if c: return self.envoyer(200, json.dumps({"ok": True, "number": c["numero"]}), "application/json")
            except ValueError as e:
                if str(e).startswith("INDISPO:"):
                    return self.envoyer(409, json.dumps({"ok": False, "error": "indisponible", "item": str(e)[8:]}, ensure_ascii=False), "application/json; charset=utf-8")
            except Exception: pass
            return self.envoyer(400, json.dumps({"ok": False}), "application/json")
        self.envoyer(404, "")

    def corps_brut(self, maxi=2000000):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(min(n, maxi))

    def route_imprimante(self, m, ch):
        # 19/12/2026 : imprimantes de La Metairie (impressions.py) : le petit programme imprimante.ps1 de chaque ordinateur
        # s'inscrit une fois avec sa propre cle, puis vient chercher ses PDF. Aucune donnee sans la bonne cle.
        import impressions as I
        J = lambda v, c=200: self.envoyer(c, json.dumps(v, ensure_ascii=False), "application/json; charset=utf-8")
        pc = (self.headers.get("X-Poste") or "").upper(); cle = self.headers.get("X-Cle") or ""
        if ch == "/api/imprimante/signe":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            I.signe(q.get("pc", [""])[0], q.get("m", [""])[0]); return J({"ok": True})
        if ch == "/api/imprimante/inscription" and m == "POST":
            return J({"ok": I.inscrire(pc, cle)})
        if not I.cle_ok(pc, cle): return J({"ok": False}, 403)
        if ch == "/api/imprimante/travaux":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            I.contact(pc, q.get("imprimante", [""])[0], q.get("imprimantes", [""])[0].split("|"), q.get("version", [""])[0], q.get("session", [""])[0])
            return J(I.pour_pont(pc, q.get("bureau", [""])[0] == "1", q.get("session", [""])[0]))
        if ch == "/api/imprimante/pdf":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); b = I.pdf(q.get("id", [""])[0], pc)
            return self.envoyer(200, b, "application/pdf") if b else J({}, 404)
        if ch == "/api/imprimante/etat" and m == "POST":
            f = json.loads(self.corps_brut() or b"{}"); return J({"ok": I.etat_du_pont(str(f.get("id", "")), f.get("etat"), pc)})
        return J({}, 404)

    def route_page_echange(self):
        # 24/12/2026 : pages Accueil des 3 ordinateurs reliees en direct (partage_pages.py). Rien sans la cle de l'ordinateur.
        import impressions as I, partage_pages as PP, restaurant as R
        pc = (self.headers.get("X-Poste") or "").upper()
        if pc == I.PAMIERS: bon = R.cle_pont_ok(self.headers.get("X-Cle-Pont") or "")
        else: bon = I.cle_ok(pc, self.headers.get("X-Cle") or "")
        J = lambda v, c=200: self.envoyer(c, json.dumps(v, ensure_ascii=False), "application/json; charset=utf-8")
        if not bon: return J({"ok": False}, 403)
        if int(self.headers.get("Content-Length") or 0) > 8000000: return J({"ok": False}, 413)
        try: corps = json.loads(self.corps_brut(8000000) or b"{}")
        except Exception: return J({"ok": False}, 400)
        return J(PP.echange(pc, corps if isinstance(corps, dict) else {}))

    def route_pont(self, m, ch):
        # Petit programme de l'ordinateur de Pamiers : imprime les commandes et garde la carte pareille des deux cotes.
        import restaurant as R
        if not R.cle_pont_ok(self.headers.get("X-Cle-Pont") or ""): return self.envoyer(403, "{}", "application/json")
        J = lambda v: self.envoyer(200, json.dumps(v, ensure_ascii=False), "application/json; charset=utf-8")
        if ch == "/api/pont/commandes":
            R.pont_contact(); return J(R.a_imprimer())
        if ch == "/api/pont/fait" and m == "POST":
            f = json.loads(self.corps_brut() or b"{}"); R.marquer_imprime(int(f["numero"]), f.get("ok"), f.get("info", "")); return J({"ok": True})
        if ch == "/api/pont/envois":
            # Factures 115 faites par le Coeur : le pont depose le PDF et le fichier .envoi a Pamiers (facturation115.py)
            import facturation115 as F; return J(F.envois_pour_pont())
        if ch == "/api/pont/envoi-pdf":
            import facturation115 as F
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); b = F.pdf_pour_pont(q.get("nom", [""])[0])
            return self.envoyer(200, b, "application/pdf") if b else self.envoyer(404, "{}", "application/json")
        if ch == "/api/pont/envois-etat" and m == "POST":
            import facturation115 as F, taches as T
            f = json.loads(self.corps_brut() or b"{}")
            return J({"ok": F.etat_du_pont(f.get("nom"), f.get("etat"), reglages(), T.envoyer_mail, T.POUR_IVO)})
        if ch == "/api/pont/impressions":
            # 19/12/2026 : Imprimante Rocade (impressions.py) : PDF recus par e-mail, imprimes par le pont sur la Brother
            import impressions as I; return J(I.pour_pont())
        if ch == "/api/pont/impression-pdf":
            import impressions as I
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); b = I.pdf(q.get("id", [""])[0])
            return self.envoyer(200, b, "application/pdf") if b else self.envoyer(404, "{}", "application/json")
        if ch == "/api/pont/impression-etat" and m == "POST":
            import impressions as I
            f = json.loads(self.corps_brut() or b"{}"); return J({"ok": I.etat_du_pont(str(f.get("id", "")), f.get("etat"))})
        if ch == "/api/pont/carte":
            if m == "POST":
                try: R.enregistrer_carte(self.corps_brut(), "pamiers"); return J({"ok": True, "empreinte": R.empreinte(R.carte_octets())})
                except Exception as e: return self.envoyer(400, json.dumps({"ok": False, "erreur": str(e)[:100]}), "application/json")
            b = R.carte_octets(); return self.envoyer(200, b, "application/json; charset=utf-8", (("X-Empreinte", R.empreinte(b)),))
        if ch == "/api/pont/etat" and m == "POST":
            f = json.loads(self.corps_brut() or b"{}")
            if isinstance(f.get("stock"), dict): R.ecrire(R.chemin("stock.json"), {str(k): int(v) for k, v in f["stock"].items()})
            if isinstance(f.get("epuises"), list): R.ecrire(R.chemin("epuises.json"), [int(x) for x in f["epuises"]])
            R.pont_contact(menu_local=bool(f.get("menu_local")), version_pont=str(f.get("version", ""))[:20], imprimante=str(f.get("imprimante", ""))[:80])
            return J({"stock_envois": R.stock_envois()})
        if ch == "/api/pont/pec":
            # Pour Claude : les dates a changer dans Amenitiz (seule chose que le serveur ne sait pas faire lui-meme)
            import pec as P
            if m == "POST":
                f = json.loads(self.corps_brut() or b"{}"); faits = P.lire(P.chemin("faits.json"), []); faits.append(str(f.get("fait"))); P.ecrire(P.chemin("faits.json"), faits[-3000:])
                e = P.lire(P.chemin("etat.json"), {}); e["actions"] = [a for a in e.get("actions", []) if a["cle"] != f.get("fait")]; P.ecrire(P.chemin("etat.json"), e)
            e = P.lire(P.chemin("etat.json"), {}); robot = P.lire(P.chemin("robot.json"), {})
            acts = [dict(a, robot=robot.get(a["cle"])) for a in e.get("actions", [])]
            return J({"controle": e.get("controle"), "actions": acts, "echecs_robot": [a for a in acts if a["robot"] and not a["robot"]["ok"]], "problemes": e.get("problemes", []),
                      "nuits_a_facturer_en_plus": extras()})
        if ch == "/api/pont/resas" and m == "POST":
            # 10/12/2026 : Pamiers envoie ses reservations, le Coeur decide les chambres (attribution + lignes du planning)
            import chambres as C
            f = json.loads(self.corps_brut(8000000) or b"{}")
            try: __import__("sms_auto").garder([x for x in f.get("resas", []) if isinstance(x, dict)])
            except Exception as x: print("sms_auto.garder :", x, flush=True)
            try: __import__("controle_factures").garder(f)
            except Exception as x: print("controle_factures.garder :", x, flush=True)
            return J(C.recevoir(f))
        if ch == "/api/pont/gmx" and m == "POST":
            # En-tetes des e-mails de la boite GMX de l'hotel, lus par le pont de Pamiers (le mot de passe reste sur l'ordinateur)
            import taches as T
            f = json.loads(self.corps_brut(5000000) or b"{}")
            n = T.recevoir_gmx(str(f.get("boite", "GMX"))[:80], str(f.get("brut", "")))
            return J({"ok": True, "recus": n})
        if ch == "/api/pont/gmx-compte":
            # 26/12/2026 (accord d'Ivo) : le pont transmet UNE fois le compte GMX deja enregistre a Pamiers ; essaye puis garde ici
            import gmx as GX
            with VERROU_GMX_COMPTE:
                if not GX.voulu(reglages()): return J({"voulu": False})
                if m != "POST": return J({"voulu": True})
                def garder(l):
                    rr = lire(REGLAGES, {}); rr["gmx_comptes"] = l; ecrire(REGLAGES, rr)
                return J(GX.recevoir(json.loads(self.corps_brut(20000) or b"{}").get("comptes"), garder))
        if ch == "/api/pont/gmx-chercher":
            # 20/12/2026 : recherche GMX demandee par Claude (app/recherches/gmx.json) ; le resultat revient en POST
            import recherche_gmx as G
            if m == "POST": return J(G.recevoir(reglages(), json.loads(self.corps_brut(60000000) or b"{}")))
            if __import__("gmx").pret(reglages()): return J({})  # le Coeur la fait lui-meme
            return J(G.demande())
        if ch == "/api/pont/fichier":
            # 21/12/2026 : fichier de Pamiers demande par Claude (app/recherches/fichier.json) ; le contenu revient en POST
            import recherche_fichier as RF
            if m == "POST": return J(RF.recevoir(reglages(), json.loads(self.corps_brut(60000000) or b"{}")))
            return J(RF.demande())
        if ch == "/api/pont/codes" and m == "POST":
            import taches as T
            T.recevoir_codes(json.loads(self.corps_brut() or b"{}")); return J({"ok": True})
        if ch == "/api/pont/codes-lus" and m == "POST":
            # 24/12/2026 : codes lus dans Lock Manager par le robot (« LIRE »), gardes seulement sur le serveur pour les SMS
            import sms_auto as SA
            SA.recevoir_lecture(json.loads(self.corps_brut() or b"{}")); return J({"ok": True})
        if ch == "/api/pont/codes-ordre":
            # 11/12/2026 : ordres du Coeur au robot des codes de La Rocade (GET = ordre a faire, POST {"id"} = ordre pris)
            import taches as T
            if m == "POST":
                T.ordre_codes_fait(str(json.loads(self.corps_brut() or b"{}").get("id", ""))); return J({"ok": True})
            return J(T.ordre_codes())
        if ch == "/api/pont/arrivees" and m == "POST":
            f = json.loads(self.corps_brut() or b"{}"); garde = ("id", "nom", "entreprise", "commentaire", "arrivee", "depart", "total", "source")
            arr = [{k: str(a.get(k, ""))[:300] for k in garde} for a in f.get("arrivees", [])[:300] if isinstance(a, dict)]
            pres = [{k: str(a.get(k, ""))[:300] for k in garde} for a in f.get("presents", [])[:400] if isinstance(a, dict)]
            R.ecrire(R.chemin("arrivees.json"), {"recu": time.time(), "arrivees": arr, "presents": pres})
            with R.VERROU:
                q = R.lire(R.chemin("vf_forcer.json"), []); R.ecrire(R.chemin("vf_forcer.json"), [])
            return J({"forcer": q})
        return self.envoyer(404, "{}", "application/json")

    def route_amz(self, m, ch):
        # Robot Amenitiz : l'extension Chrome de l'ordinateur de Pamiers (deja connectee a Amenitiz) vient chercher
        # les dates a changer et rend le resultat. Cle dans l'adresse ou le corps (pas d'en-tete : requete simple).
        import pec as P, restaurant as R
        J = lambda v, c=200: self.envoyer(c, json.dumps(v, ensure_ascii=False), "application/json; charset=utf-8", (("Access-Control-Allow-Origin", "*"),))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        corps = {}
        if m == "POST":
            try: corps = json.loads(self.corps_brut() or b"{}")
            except Exception: corps = {}
        qui = R.cle_robot_ok(corps.get("cle") or q.get("cle", [""])[0])
        if not qui: return J({"ok": False}, 403)
        # Battement de coeur des robots Amenitiz (pour la surveillance du Coeur)
        bc = P.lire(P.chemin("robots-contact.json"), {}); bc[qui] = time.time(); P.ecrire(P.chemin("robots-contact.json"), bc)
        robot = P.lire(P.chemin("robot.json"), {})
        if ch == "/api/amz/gmail" and m == "POST":
            # 12/12/2026 : boites Gmail ouvertes dans le Chrome de l'hotel, lues par l'extension (flux des non lus), sans code.
            import taches as T
            return J({"ok": True, "nouveaux": T.recevoir_gmail_chrome(corps.get("boites") or [])})
        if ch == "/api/amz/jobs":
            e = P.lire(P.chemin("etat.json"), {}); faits = set(P.lire(P.chemin("faits.json"), []))
            jobs = [{"cle": a["cle"], "id": a["id"], "apres": a["apres"], "avant": a["avant"], "qui": a["qui"], "chambre": a["chambre"]}
                    for a in e.get("actions", []) if a["cle"] not in faits and (a["cle"] not in robot or robot[a["cle"]].get("essais", 0) < (6 if "pas encore allou" in str(robot[a["cle"]].get("info", "")) else 3))]
            return J({"jobs": jobs[:3]})
        if ch == "/api/amz/jobs2":
            # Nouveaux travaux (09/12/2026) : creer les reservations 115 / Departement / Prefecture lues dans les e-mails
            e = P.lire(P.chemin("etat.json"), {}); faits = set(P.lire(P.chemin("faits.json"), []))
            # 14/12/2026 : un doublon a ete cree (deux robots, ou un nouvel essai avant qu'Amenitiz montre la 1re creation).
            # Desormais : UNE creation a la fois, donnee a UN seul robot, et pas redonnee avant 15 minutes.
            with VERROU_PEC:
                enc = P.lire(P.chemin("encours.json"), {}); now = time.time()
                enc = {k: v for k, v in enc.items() if now - v < 86400}
                # 20/12/2026 (Ivo) : les reservations Agoda lues dans les e-mails passent par le meme robot (app/agoda.py)
                try:
                    import agoda as AG; en_plus = AG.jobs()
                except Exception: en_plus = []
                # 28/12/2026 (Ivo) : reservations dictees a Claude (app/resa_ivo.py), seulement pour l'extension 3.16 ou plus
                if "ivo=1" in self.path:
                    try: import resa_ivo; en_plus = resa_ivo.jobs() + en_plus
                    except Exception: pass
                # 01/01/2027 (Ivo) : reservations payees sur notre site, en premier (extension 3.19 ou plus : telephone, e-mail et bon type de chambre)
                if "site=1" in self.path:
                    try: import vente_directe; en_plus = vente_directe.jobs() + en_plus
                    except Exception: pass
                jobs = [j for j in [x for x in en_plus if x.get("site")] + e.get("creer", []) + [x for x in en_plus if not x.get("site")] if j["cle"] not in faits and not (robot.get(j["cle"]) or {}).get("ok")
                        and (robot.get(j["cle"]) or {}).get("essais", 0) < 3 and now - enc.get(j["cle"], 0) > 900][:1]
                for j in jobs: enc[j["cle"]] = now
                P.ecrire(P.chemin("encours.json"), enc)
            return J({"jobs": jobs})
        if ch == "/api/amz/jobs3":
            # 10/12/2026 : mettre chaque reservation sur la ligne de sa vraie chambre dans le planning Amenitiz
            import chambres as C
            return J({"jobs": C.jobs(multi="multi=1" in self.path)[:5]})
        if ch == "/api/amz/jobs4":
            # 10/12/2026 : chercher dans toutes les reservations Amenitiz (meme passees) un client 115 introuvable
            e = P.lire(P.chemin("etat.json"), {}); rc = P.lire(P.chemin("recherches.json"), {})
            jobs = [j for j in e.get("chercher", []) if not (rc.get(j["cle"]) or {}).get("ok") and (rc.get(j["cle"]) or {}).get("essais", 0) < 3]
            return J({"jobs": jobs[:3]})
        if ch == "/api/amz/canaux" and m == "POST":
            P.ecrire(P.chemin("canaux.json"), {"agoda": bool(corps.get("agoda")), "connexions": str(corps.get("connexions", ""))[:500], "quand": time.strftime("%d/%m/%Y %H:%M")})
            return J({"ok": True})
        if ch == "/api/amz/resultat" and m == "POST":
            k = str(corps.get("action", ""))
            if k.startswith("cherche-"):
                rc = P.lire(P.chemin("recherches.json"), {})
                tr = [{x: str(b.get(x, ""))[:40] for x in ("ref", "arrivee", "depart", "chambre", "statut")} for b in (corps.get("trouve") or [])[:5] if isinstance(b, dict)]
                rc[k] = {"ok": bool(corps.get("ok")), "trouve": tr, "info": str(corps.get("info", ""))[:200], "quand": time.strftime("%d/%m/%Y %H:%M"),
                         "essais": (rc.get(k) or {}).get("essais", 0) + (0 if corps.get("ok") else 1)}
                P.ecrire(P.chemin("recherches.json"), dict(list(rc.items())[-500:])); return J({"ok": True})
            if k.startswith("ligne-") or k.startswith("claude-"):
                import chambres as C
                C.resultat(k, corps.get("ok"), corps.get("info", "")); return J({"ok": True})
            robot[k] = {"ok": bool(corps.get("ok")), "info": str(corps.get("info", ""))[:300], "quand": time.strftime("%d/%m/%Y %H:%M"),
                        "essais": (robot.get(k) or {}).get("essais", 0) + (0 if corps.get("ok") else 1)}
            if k.startswith("creer-"):
                j = next((x for x in P.lire(P.chemin("etat.json"), {}).get("creer", []) if x["cle"] == k), {})
                cr = P.lire(P.chemin("crees.json"), []); cr.append(dict(j, ok=bool(corps.get("ok")), info=robot[k]["info"], quand=robot[k]["quand"])); P.ecrire(P.chemin("crees.json"), cr[-500:])
            P.ecrire(P.chemin("robot.json"), dict(list(robot.items())[-2000:]))
            if corps.get("ok"):
                faits = P.lire(P.chemin("faits.json"), []); faits.append(k); P.ecrire(P.chemin("faits.json"), faits[-3000:])
                e = P.lire(P.chemin("etat.json"), {}); fait = [a for a in e.get("actions", []) if a["cle"] == k]
                e["actions"] = [a for a in e.get("actions", []) if a["cle"] != k]; e.setdefault("robot_fait", []).extend(fait); P.ecrire(P.chemin("etat.json"), e)
            return J({"ok": True})
        return J({"ok": False}, 404)

    # ---------- Mise a jour automatique des bras (Ivo, 12/12/2026) ----------
    # Le Coeur distribue lui-meme les programmes des ordinateurs (dossier app/bras, meme code que le depot public GitHub,
    # aucune donnee client ni cle). Le gardien de chaque ordinateur lit /bras/liste.json toutes les 10 minutes,
    # telecharge ce qui a change, verifie l'empreinte (et la syntaxe des .ps1), garde l'ancienne version et revient en arriere si la page ne repart pas.
    def route_bras(self, ch):
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bras")
        liste = lire(os.path.join(d, "liste.json"), {"fichiers": []})
        if ch == "/bras/liste.json":
            out = []
            for f in liste.get("fichiers", []):
                try:
                    with open(os.path.join(d, f["nom"]), "rb") as h: b = h.read()
                    out.append(dict(f, sha256=hashlib.sha256(b).hexdigest().upper(), taille=len(b)))
                except Exception: pass
            return self.envoyer(200, json.dumps({"ok": True, "fichiers": out}, ensure_ascii=False), "application/json; charset=utf-8")
        if ch == "/bras/rapport":
            # 13/12/2026 : chaque ordinateur envoie aussi son rapport directement au Coeur (sans dossier partage).
            # Pas de donnees clients (numeros de reservation + empreintes seulement). Taille et nom controles.
            if self.command != "POST": return self.envoyer(405, "POST", "text/plain; charset=utf-8")
            try:
                r = json.loads(self.corps_brut(400000).decode("utf-8-sig"))
                if not isinstance(r, dict): raise ValueError("forme")
                pc = str(r.get("ordinateur") or "").upper()
                if not re.fullmatch(r"[A-Z0-9-]{3,20}", pc): raise ValueError("nom")
                d2 = os.path.join(DATA, "bras-rapports"); os.makedirs(d2, exist_ok=True)
                tmp = os.path.join(d2, pc + ".tmp")
                with open(tmp, "w", encoding="utf-8") as h: json.dump(r, h, ensure_ascii=False)
                os.replace(tmp, os.path.join(d2, pc + ".json"))
                return self.envoyer(200, '{"ok":true}', "application/json")
            except Exception:
                return self.envoyer(400, '{"ok":false}', "application/json")
        nom = ch[len("/bras/f/"):] if ch.startswith("/bras/f/") else ""
        if nom and nom in {f["nom"] for f in liste.get("fichiers", [])}:
            with open(os.path.join(d, nom), "rb") as h: b = h.read()
            return self.envoyer(200, b, "application/octet-stream")
        return self.envoyer(404, "introuvable", "text/plain; charset=utf-8")

    def route_carte(self, m, ch):
        # Page de gestion de la carte (la meme qu'a Pamiers : micro + ecrit), protegee par le code.
        import restaurant as R
        if ch == "/carte":
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gestion.html"), "rb") as h: return self.envoyer(200, h.read())
        if ch == "/menu.json": return self.envoyer(200, R.carte_octets() or b'{"categories":[]}', "application/json; charset=utf-8")
        if ch == "/api/admin/menu" and m == "POST":
            try: R.enregistrer_carte(self.corps_brut(), "serveur"); return self.envoyer(200, '{"ok":true}', "application/json")
            except Exception: return self.envoyer(400, '{"ok":false}', "application/json")
        if ch == "/api/admin/stock":
            if m == "POST":
                try:
                    f = json.loads(self.corps_brut() or b"{}"); n = f.get("n")
                    if n is not None and n != "":
                        n = int(n)
                        if not 0 <= n <= 9999: raise ValueError
                    else: n = None
                    return self.envoyer(200, json.dumps(R.changer_stock(int(f["id"]), n)), "application/json")
                except Exception: return self.envoyer(400, '{"ok":false}', "application/json")
            return self.envoyer(200, json.dumps(R.stock()), "application/json")
        return self.envoyer(404, "")

    def page_restaurant(self, m):
        import restaurant as R
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if m == "POST":
            f = self.formulaire()
            if f.get("copier"): R.importer(True)
            return self.aller("/restaurant")
        if q.get("ticket"):
            t = next((t for t in R.lire(R.chemin("tickets.json"), []) if str(t["numero"]) == q["ticket"][0]), None)
            if not t: return self.envoyer(404, page("Ticket", "<div class=carte>Ticket introuvable.</div>"))
            corps = (R.STYLE_TICKET + '<p class=np style="font-size:17px">La facture officielle est imprimée à Pamiers par la Brother.</p>'
                     '<button class=np onclick="print()" style="font-size:22px;padding:14px;width:100%">🖨 Imprimer ces tickets</button>' + "".join(R.ticket_html(t, s) for s in ("cuisine", "reception")))
            return self.envoyer(200, f"<!DOCTYPE html><html lang=fr><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Ticket {t['numero']}</title></head><body>{corps}</body></html>")
        e = R.etat(); tickets = R.lire(R.chemin("tickets.json"), [])[-40:][::-1]; att = [c for c in R.commandes() if not c.get("ticket")]
        pt = R.pont(); toutes = {c["numero"]: c for c in R.commandes()}
        if R.pont_actif(3): etat_i = f'<p class=ok>✅ Imprimante de Pamiers reliée (dernier contact {pt.get("contact_txt", "")[11:]})</p>'
        elif pt.get("contact"): etat_i = f'<p class=ko>⚠️ Ordinateur de Pamiers sans nouvelles depuis le {html.escape(pt.get("contact_txt", ""))} : les commandes attendent et s’imprimeront dès son retour.</p>'
        else: etat_i = '<p class=ko>⏳ Imprimante de Pamiers pas encore reliée.</p>'
        if pt.get("menu_local") is False: etat_i += '<p class=ko>⚠️ Le logiciel du menu de Pamiers ne répond pas (réparation automatique en cours).</p>'
        for a in R.alertes(): etat_i += f'<p class=ko>⚠️ {html.escape(a)}</p>'
        def impr(t):
            ps = [toutes.get(n, {}).get("pamiers") for n in t.get("commandes", []) if toutes.get(n, {}).get("brut")]
            if not ps: return ""
            if all(p and p.get("ok") for p in ps): return "🖨 ✅"
            if any(p and not p.get("ok") for p in ps): return "❌ " + html.escape(next(p["info"] for p in ps if p and not p.get("ok")))
            return "⏳"
        hote = (self.headers.get("Host") or "").split(":")[0]
        menu = "https://menu." + hote
        etat_c = f'<p class=ok>✅ Carte copiée depuis Pamiers le {e["derniere_copie"]}</p>' if e.get("derniere_copie") else ""
        if e.get("erreur"): etat_c += f'<p class=ko>⚠️ {html.escape(e["erreur"])}</p>'
        lst = "".join(f'<tr><td><a href="/restaurant?ticket={t["numero"]}">Bon {t["numero"]}</a></td><td>{R.nom_table(t["table"])}</td><td>{t["heure"][11:]}</td>'
                      f'<td>{R.eur(sum(l["qte"] * l["prix"] for l in t["lignes"]))}</td><td>{impr(t)}</td></tr>' for t in tickets)
        modif = f'<p><small>Carte modifiée le {html.escape(pt["carte_modifiee"])}</small></p>' if pt.get("carte_modifiee") else ""
        corps = (f'<div class=carte><h2>🎤 La carte</h2>{modif}<a class="gros vert" href="/carte">🎤 Changer la carte (à la voix ou par écrit)</a></div>'
                 f'<div class=carte><h2>🖨 Impression à Pamiers</h2>{etat_i}</div>'
                 f'<div class=carte><h2>🍽️ Menu des clients</h2>{etat_c}<a class="gros gris" href="{menu}/?table=1" target=_blank>Voir le menu (table 1)</a>'
                 f'<a class="gros gris" href="{menu}/?tablette=1" target=_blank>Mode tablette (choix de la table)</a>'
                 f'<form method=post><input type=hidden name=copier value=1><button class="gros">🔄 Recopier la carte de Pamiers maintenant</button></form></div>'
                 f'<div class=carte><h2>Commandes</h2><a class="gros vert" href="/commandes">📺 Voir les commandes en direct</a><p>{len(att)} commande(s) en attente de regroupement (90 s par table).</p>'
                 f'<table><tr><th>Bon</th><th>Table</th><th>Heure</th><th>Total</th><th>Pamiers</th></tr>{lst or "<tr><td colspan=5>Aucune commande pour l’instant.</td></tr>"}</table></div>')
        self.envoyer(200, page("🍽️ Restaurant La Rocade", corps))

    def page_collecteur(self):
        import collecteur as C
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); cat = q.get("cat", [""])[0]; boite = q.get("boite", [""])[0]
        tous = C.tout(); compte = {}
        for x in tous: compte[x["cat"]] = compte.get(x["cat"], 0) + 1
        ordre = [c for c, _, _ in C.CATEGORIES if c != "pub"] + ["autres", "pub"]
        boutons = "".join(f'<a class="gros {"vert" if c == cat else "gris"}" style="padding:12px;font-size:17px;margin:8px 0 0" href="/collecteur?cat={c}">{C.NOMS[c]} ({compte.get(c, 0)})</a>' for c in ordre)
        liste = [x for x in tous if (not cat or x["cat"] == cat) and (not boite or x["boite"] == boite)][:200]
        lig = "".join(f'<tr><td><small>{html.escape(x["jour"])}</small></td><td><b>{html.escape(x["objet"] or "(sans objet)")}</b><br><small>{html.escape(x["de"])}</small>'
                      f'<br><small style="color:#1f3a5f">📬 {html.escape(x["boite"])}{"" if cat else " · " + C.NOMS[x["cat"]]}</small></td></tr>' for x in liste)
        boites = sorted({x["boite"] for x in tous})
        corps = (f'<div class=carte><p>Toutes vos boîtes au même endroit : <b>{len(tous)}</b> e-mails récents, triés automatiquement. Vos boîtes ne sont jamais modifiées.</p>'
                 f'<a class="gros {"vert" if not cat else "gris"}" style="padding:12px;font-size:17px;margin:8px 0 0" href="/collecteur">📥 Tout ({len(tous)})</a>{boutons}</div>'
                 f'<div class=carte style="overflow-x:auto"><h2>{C.NOMS.get(cat, "📥 Tout")}</h2><table>{lig or "<tr><td>Rien pour l’instant.</td></tr>"}</table></div>'
                 f'<div class=carte><small>Boîtes reliées : {html.escape(", ".join(boites))}</small></div>')
        self.envoyer(200, page("📬 Collecteur 2027", corps))

    def page_pec(self, m):
        import pec as P, taches as T
        msg = ""
        if m == "POST":
            f = self.formulaire()
            if f.get("fait"):
                faits = P.lire(P.chemin("faits.json"), []); faits.append(f["fait"]); P.ecrire(P.chemin("faits.json"), faits[-3000:])
                e = P.lire(P.chemin("etat.json"), {}); e["actions"] = [a for a in e.get("actions", []) if a["cle"] != f["fait"]]; P.ecrire(P.chemin("etat.json"), e)
                msg = "<p class=ok>✅ Noté comme fait.</p>"
            elif f.get("extra_nom"):
                try:
                    du, au = date.fromisoformat(f["extra_du"]), date.fromisoformat(f["extra_au"])
                    assert au > du and f.get("extra_org") in ("115", "CD", "PREF")
                    ex = extras(); ex.append({"org": f["extra_org"], "nom": f["extra_nom"].strip()[:80], "chambre": f.get("extra_ch", "").strip()[:10],
                                              "du": du.isoformat(), "au": au.isoformat(), "pension": bool(f.get("extra_pension")), "ajoute": time.strftime("%d/%m/%Y %H:%M")})
                    ecrire(EXTRAS, ex); msg = "<p class=ok>✅ Nuit(s) ajoutée(s) à la prochaine facture.</p>"
                except Exception: msg = "<p class=ko>❌ Dates ou organisme incorrects.</p>"
            elif f.get("regle_nom"):
                try:
                    du, au = date.fromisoformat(f["regle_du"]), date.fromisoformat(f["regle_au"])
                    assert au >= du and f.get("regle_repas") in ("0", "1", "2")
                    rg = regles_repas(); rg.append({"nom": f["regle_nom"].strip()[:80], "du": du.isoformat(), "au": au.isoformat(), "repas": int(f["regle_repas"]),
                                                    "pdj": bool(f.get("regle_pdj")), "note": f.get("regle_note", "").strip()[:200], "ajoute": time.strftime("%d/%m/%Y %H:%M")})
                    ecrire(REGLES_REPAS, rg); msg = "<p class=ok>✅ Règle spéciale enregistrée : elle passe avant les fiches du 115.</p>"
                except Exception: msg = "<p class=ko>❌ Règle incorrecte (dates ou nombre de repas).</p>"
            elif f.get("chfix_nom") and f.get("chfix_ch"):
                cf = lire(CHAMBRES_FIXEES, {}); cf[f["chfix_nom"].strip()[:60]] = f["chfix_ch"].strip()[:6]; ecrire(CHAMBRES_FIXEES, cf)
                msg = "<p class=ok>✅ Chambre enregistrée.</p>"
            elif f.get("regle_suppr"):
                rg = regles_repas(); i = int(f["regle_suppr"]) - 1
                if 0 <= i < len(rg): rg.pop(i); ecrire(REGLES_REPAS, rg)
                msg = "<p class=ok>✅ Règle retirée.</p>"
            elif f.get("extra_suppr"):
                ex = extras(); i = int(f["extra_suppr"]) - 1
                if 0 <= i < len(ex): ex.pop(i); ecrire(EXTRAS, ex)
                msg = "<p class=ok>✅ Retiré.</p>"
            elif f.get("controler"):
                try: P.controler(reglages()); msg = "<p class=ok>✅ Contrôle refait à l'instant.</p>"
                except Exception as x: msg = f"<p class=ko>❌ {html.escape(str(x))[:200]}</p>"
        e = P.lire(P.chemin("etat.json"), {}); robot = P.lire(P.chemin("robot.json"), {})
        def rob(a):
            x = robot.get(a["cle"])
            if not x: return "<p><small>🤖 Le robot de Pamiers va le faire tout seul (dans les minutes qui viennent).</small></p>"
            return f'<p class=ko>🤖 Le robot n\'a pas pu le faire ({html.escape(x["info"])}). Claude ou vous devez le faire.</p>'
        fait_robot = "".join(f'<li>{html.escape(a["qui"])} (ch. {html.escape(a["chambre"])}) : départ {a["avant"]} → {a["apres"]}</li>' for a in e.get("robot_fait", [])[-10:][::-1])
        acts = "".join(f'<div class=carte style="border-left:10px solid #e65100"><b style="font-size:19px">{html.escape(a["qui"])} — chambre {html.escape(a["chambre"])}</b>'
                       f'<p>Départ dans Amenitiz : <b>{a["avant"]}</b> → à mettre au <b>{a["apres"]}</b><br><small>{html.escape(a["pourquoi"])}</small></p>{rob(a)}'
                       f'<a class="gros gris" href="{html.escape(a["lien"])}" target=_blank>Ouvrir dans Amenitiz</a>'
                       f'<form method=post><input type=hidden name=fait value="{html.escape(a["cle"])}"><button class="gros vert">✅ C\'est changé</button></form></div>' for a in e.get("actions", []))
        pbs = "".join(f"<li>{html.escape(p['texte'])}</li>" for p in e.get("problemes", []))
        lig = "".join(f'<tr><td>{f["organisme"]}</td><td>{html.escape(f["chambre"])}</td><td><a href="{html.escape(f["lien"])}" target=_blank>{html.escape(f["qui"])}</a></td>'
                      f'<td>{html.escape(f.get("depart") or "")}</td><td>{html.escape(f.get("fin_pec") or "")}</td><td>{html.escape(f.get("dernier_mail") or "")}</td>'
                      f'<td>{"⛔ " + html.escape(f["arret"]) if f.get("arret") else ""}</td></tr>' for f in e.get("fiches", []))
        corps = (f'<div class=carte>{msg}<p>Dernier contrôle : <b>{html.escape(e.get("controle", "pas encore"))}</b> (tous les jours à 11 h 50 et 19 h 50)</p>'
                 '<form method=post><input type=hidden name=controler value=1><button class="gros">🔄 Contrôler maintenant</button></form></div>'
                 f'<h2>🔄 Dates à changer dans Amenitiz ({len(e.get("actions", []))})</h2>' + (acts or "<div class=carte>✅ Rien à changer.</div>") +
                 (f'<h2>🤖 Changé tout seul par le robot</h2><div class=carte><ul>{fait_robot}</ul></div>' if fait_robot else "") +
                 f'<h2>⚠️ À regarder ({len(e.get("problemes", []))})</h2><div class=carte>' + (f"<ul>{pbs}</ul>" if pbs else "✅ Rien.") + '</div>' + (('<h2>🔎 Retrouvés par le robot dans Amenitiz</h2><div class=carte><ul>' + "".join(f"<li>{html.escape(t)}</li>" for t in e.get("trouves", [])) + '</ul></div>') if e.get("trouves") else '') +
                 f'<h2>Clients 115 et Département présents</h2><div class=carte style="overflow-x:auto"><table><tr><th>Org.</th><th>Ch.</th><th>Client</th><th>Départ Amenitiz</th><th>Fin PEC lue</th><th>Dernier e-mail</th><th>Arrêt</th></tr>{lig}</table></div>')
        # Derniers e-mails lus (115 et Departement), avec ce que le serveur en a compris
        def resume(x):
            fi = "; ".join(f'{p["nom"]} {p["prenom"]}' + (f' du {f.get("du")} au {f.get("au")}' if f.get("du") else "")
                           + (f' — <b>repas : {html.escape(f["restauration"])}</b>' if f.get("restauration") else "")
                           + (f' — <b>☑ {NOMS_REGIME.get(f["repas_coche"], "")}</b>' if f.get("repas_coche") else (' — <span class=ko>case repas non lue</span>' if "coche_diag" in f else ""))
                           + (f' — <b>cases cochées : {html.escape(f["champs"])}</b>' if f.get("champs") else "")
                           + (f' — <i>{html.escape(f["observations"])}</i>' if f.get("observations") else "")
                           for f in x.get("fiches", []) for p in (f.get("personnes") or [{}])[:1] if p)
            return (("⛔ ARRÊT — " if x.get("arret") else "") + (fi or ("dates : " + ", ".join(x.get("dates", [])[:4]) if x.get("dates") else "")) +
                    ("<br><small>" + html.escape(x.get("texte", "")[:260]) + "</small>" if x.get("organisme") == "CD" or not fi else ""))
        acr = e.get("creer", []); cr = P.lire(P.chemin("crees.json"), [])[-15:][::-1]
        corps += (f'<h2>🆕 Réservations à créer par le robot ({len(acr)})</h2><div class=carte>' +
                  ("<ul>" + "".join(f'<li><b>{html.escape(j["nom"])} {html.escape(j["prenom"])}</b> ({j["organisme"]}) — chambre {j["chambre"] or "?"} — du {j["arrivee"][8:]}/{j["arrivee"][5:7]} au {j["depart"][8:]}/{j["depart"][5:7]} ({j["nuits"]} nuit(s))'
                                  + (f' <span class=ko>— robot : {html.escape((robot.get(j["cle"]) or {}).get("info", ""))}</span>' if robot.get(j["cle"]) and not robot[j["cle"]]["ok"] else "") + '</li>' for j in acr) + "</ul>" if acr else "✅ Rien à créer.") + '</div>'
                  + ('<h2>🤖 Créé par le robot</h2><div class=carte><ul>' + "".join(f'<li>{"✅" if x.get("ok") else "❌"} {html.escape(x.get("nom", ""))} — ch. {x.get("chambre") or "?"} — {html.escape(x.get("info", ""))} ({html.escape(x.get("quand", ""))})</li>' for x in cr) + '</ul></div>' if cr else ""))
        ex = extras(); org_n = {"115": "115", "CD": "Département", "PREF": "Préfecture"}
        corps += ('<h2>🧾 Nuits à facturer en plus (pas dans Amenitiz)</h2><div class=carte>'
                  + ("<ul>" + "".join(f'<li><b>{html.escape(x["nom"])}</b> ({org_n.get(x["org"], x["org"])}) — ch. {html.escape(x["chambre"])} — du {x["du"][8:]}/{x["du"][5:7]} au {x["au"][8:]}/{x["au"][5:7]}'
                                      f'{" — pension complète" if x.get("pension") else ""} <form method=post style="display:inline"><button name=extra_suppr value="{i + 1}">Retirer</button></form></li>' for i, x in enumerate(ex)) + "</ul>" if ex else "<small>Aucune.</small>")
                  + '<form method=post style="margin-top:10px"><select name=extra_org><option value=CD>Département</option><option value=115>115</option><option value=PREF>Préfecture</option></select> '
                    '<input name=extra_nom placeholder="Nom" required> <input name=extra_ch placeholder="Chambre" size=4> du <input type=date name=extra_du required> au <input type=date name=extra_au required> '
                    '<label><input type=checkbox name=extra_pension value=1 checked> pension complète</label> <button>Ajouter</button></form>'
                    '<p><small>Ces nuits sont ajoutées automatiquement à la facture du mois (Département) ou de la quinzaine (115).</small></p></div>')
        rg = regles_repas()
        corps += ('<h2>🍽️ Règles spéciales des repas (passent avant les fiches du 115)</h2><div class=carte>'
                  + ("<ul>" + "".join(f'<li><b>{html.escape(x["nom"])}</b> — du {x["du"][8:]}/{x["du"][5:7]} au {x["au"][8:]}/{x["au"][5:7]} : {x["repas"]} repas par jour'
                                      f'{" + petit déjeuner" if x.get("pdj") else ", sans petit déjeuner"}' + (f' <small>({html.escape(x["note"])})</small>' if x.get("note") else "") +
                                      f' <form method=post style="display:inline"><button name=regle_suppr value="{i + 1}">Retirer</button></form></li>' for i, x in enumerate(rg)) + "</ul>" if rg else "<small>Aucune.</small>")
                  + '<form method=post style="margin-top:10px"><input name=regle_nom placeholder="Nom" required> du <input type=date name=regle_du required> au <input type=date name=regle_au required> '
                    '<select name=regle_repas><option value=2>2 repas/jour (midi + soir)</option><option value=1>1 repas/jour</option><option value=0>aucun repas</option></select> '
                    '<label><input type=checkbox name=regle_pdj value=1 checked> petit déjeuner</label> <input name=regle_note placeholder="Pourquoi (ex. mail du 115 du 28/11)" size=30> <button>Ajouter</button></form>'
                    '<p><small>Pour les cas où le 115 se trompe ou change les repas par simple e-mail : la facture suit cette règle.</small></p>'
                    '<form method=post>Chambre d\'un client déjà parti : <input name=chfix_nom placeholder="Nom" required> <input name=chfix_ch placeholder="Chambre" size=4 required> <button>Enregistrer</button></form></div>')
        mails = P.lire(P.chemin("emails.json"), [])[-25:][::-1]
        corps += ('<h2>📩 Derniers e-mails 115 et Département</h2><div class=carte style="overflow-x:auto"><table><tr><th>Reçu</th><th>Org.</th><th>Objet</th><th>Lu par le serveur</th></tr>' +
                  "".join(f'<tr><td>{html.escape(x["quand"][8:10] + "/" + x["quand"][5:7] + " " + x["quand"][11:16])}</td><td>{x["organisme"]}</td><td>{html.escape(x.get("objet", "")[:90])}</td><td>{resume(x)}</td></tr>' for x in mails) +
                  '</table></div>')
        self.envoyer(200, page("🏨 115 et Département", corps))

    def page_prospection(self, m):
        import prospection as PR
        msg = ""; liste = PR.contacts()
        if m == "POST":
            f = self.formulaire()
            if f.get("p_email") and "@" in f["p_email"]:
                liste.append({"nom": f.get("p_nom", "").strip()[:80], "email": f["p_email"].strip()[:120], "phrase": f.get("p_phrase", "").strip()[:400],
                              "modele": f.get("p_modele") if f.get("p_modele") in ("soiree", "formation", "reception") else "soiree",
                              "ajoute": time.strftime("%d/%m/%Y %H:%M")})
                PR.ecrire(PR.FICH, liste); msg = "<p class=ok>✅ Contact ajouté : il recevra l'e-mail au prochain passage (9 h 35 ou 14 h 35, jours ouvrés).</p>"
            elif f.get("p_pause"):
                i = int(f["p_pause"]) - 1
                if 0 <= i < len(liste): liste[i]["pause"] = not liste[i].get("pause"); PR.ecrire(PR.FICH, liste)
                msg = "<p class=ok>✅ Changé.</p>"
            elif f.get("p_suppr"):
                i = int(f["p_suppr"]) - 1
                if 0 <= i < len(liste) and not liste[i].get("envoi1"): liste.pop(i); PR.ecrire(PR.FICH, liste)
                msg = "<p class=ok>✅ Retiré.</p>"
        def et(c):
            if c.get("repondu"): return "📩 A répondu"
            if c.get("erreur"): return "❌ " + c["erreur"]
            if c.get("pause"): return "⏸ En pause"
            s = [x for x, k in (("1er e-mail", "envoi1"), ("relance 1", "relance1"), ("relance 2", "relance2")) if c.get(k)]
            return ("✅ " + ", ".join(s) + " envoyé(s)") if s else "⏳ En attente du 1er envoi"
        lig = "".join(f'<tr><td>{html.escape(c["nom"])}</td><td>{html.escape(c["email"])}</td><td>{et(c)}</td>'
                      f'<td><form method=post style="display:inline"><button name=p_pause value="{i + 1}">{"Reprendre" if c.get("pause") else "Pause"}</button></form>'
                      + (f' <form method=post style="display:inline"><button name=p_suppr value="{i + 1}">Retirer</button></form>' if not c.get("envoi1") else "") + '</td></tr>'
                      for i, c in enumerate(liste))
        corps = (f'<div class=carte>{msg}<p>Offre Soirée étape 2027 (104,90 € / 144,90 €) envoyée aux entreprises. Relance 1 le <b>11/01/2027</b>, relance 2 le <b>02/02/2027</b>. '
                 'Une entreprise qui répond ne reçoit plus rien et vous êtes prévenu par e-mail.</p></div>'
                 f'<div class=carte style="overflow-x:auto"><table><tr><th>Entreprise</th><th>E-mail</th><th>Où en est-on</th><th></th></tr>{lig}</table></div>'
                 '<div class=carte><b>Ajouter une entreprise</b><form method=post><input name=p_nom placeholder="Entreprise" required> <input name=p_email placeholder="E-mail" required> '
                 '<input name=p_phrase placeholder="Phrase personnalisée (facultatif)" size=50> <select name=p_modele><option value=soiree>Entreprise (Soirée étape)</option><option value=formation>Centre de formation</option><option value=reception>Lieu de réception</option></select> <button class="gros vert">Ajouter</button></form></div>')
        self.envoyer(200, page("📨 Prospection entreprises", corps))

    def page_coeur(self):
        """Le Coeur : l'etat de chaque morceau du systeme sur une seule page (vert / orange / rouge)."""
        import pec as P, restaurant as R
        maint = time.time()
        def age(t):
            if not t: return None
            return maint - t
        def txt_age(sec):
            if sec is None: return "jamais"
            m = int(sec // 60)
            return "à l'instant" if m < 1 else f"il y a {m} min" if m < 60 else f"il y a {m // 60} h" if m < 2880 else f"il y a {m // 1440} jours"
        lignes = []  # (couleur, titre, detail)
        e = lire(os.path.join(DATA, "etat.json"), {}); pbs = e.get("problemes", [])
        try:
            import datetime as _d; ctl = _d.datetime.strptime(e.get("date", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_d.timezone.utc).timestamp()
        except Exception: ctl = None
        lignes.append(("vert" if ctl and age(ctl) < 900 and not pbs else "rouge", "🫀 Le Cœur (serveur)",
                       f"Contrôle et réparation automatiques toutes les 5 min — dernier : {txt_age(age(ctl))}" + ("".join(f"<br>⚠️ {html.escape(x)}" for x in pbs))))
        t = lire(os.path.join(DATA, "taches.json"), {})
        ko = [k for k, v in t.items() if v.get("ok") is False]
        lignes.append(("vert" if not ko else "orange", "⚙️ Tâches automatiques", f"{len(t)} tâches" + (f" — en échec : {', '.join(ko)}" if ko else " — toutes OK")))
        c = t.get("cles", {})
        lignes.append(("vert" if c.get("ok") else "rouge" if c.get("ok") is False else "orange", "🔐 Coffre des codes (VosFactures, Gmail)",
                       f"Testés toutes les heures — dernier test : {html.escape(c.get('dernier', 'pas encore'))} — {html.escape(str(c.get('resultat', ''))[:120])}"))
        pt = R.pont(); a = age(pt.get("contact"))
        lignes.append(("vert" if a is not None and a < 900 else "rouge", "🖥️ Ordinateur de Pamiers (pont)", f"Dernier contact : {txt_age(a)} — version du pont : {html.escape(str(pt.get('version_pont') or '?'))}"))
        bc = P.lire(P.chemin("robots-contact.json"), {})
        for nom in sorted(set(["Pamiers", "Metairie-etage"]) | set(bc)):
            a = age(bc.get(nom))
            lignes.append(("vert" if a is not None and a < 900 else "orange" if a is not None and a < 86400 else "rouge",
                           f"🤖 Robot Amenitiz — {html.escape(nom)}", f"Dernier passage : {txt_age(a)}" + ("" if bc.get(nom) else " (pas encore installé ici)")))
        ac = lire(os.path.join(DATA, "accueil-etat.json"), {})
        for o in ac.get("ordinateurs", []):
            if not o.get("installe"): lignes.append(("orange", f"📋 Page Accueil — {html.escape(o['nom'])}", "Contrôle pas encore installé sur cet ordinateur")); continue
            m = o.get("minutes", 9999)
            lignes.append(("vert" if m < 20 and o.get("page") else "orange" if m < 180 else "rouge", f"📋 Page Accueil — {html.escape(o['nom'])}",
                           f"Dernier contrôle : il y a {m} min" + (" — réparé : " + html.escape(", ".join(o["reparations"])) if o.get("reparations") else "")))
            dg = o.get("diagnostic") or {}
            if dg.get("chrome") is False:
                lignes.append(("rouge", f"🌐 {html.escape(o['nom'])} : Chrome fermé", "Chrome n'a pas pu être rouvert tout seul : Amenitiz n'envoie plus rien à la page Accueil."))
        if ac.get("differences"): lignes.append(("rouge", "📋 Pages Accueil différentes", html.escape(json.dumps(ac["differences"], ensure_ascii=False))[:300]))
        pa = lire(os.path.join(DATA, "partage-etat.json"), {})
        for ap in pa.get("appareils", []):
            lignes.append(("vert" if ap.get("connecte") else "orange", f"📁 Dossier partagé — {html.escape(ap['nom'])}", "Connecté" if ap.get("connecte") else f"Pas connecté (vu : {html.escape(ap.get('vu') or 'jamais')})"))
        sv = lire(os.path.join(DATA, "sauvegarde-etat.json"), {}); a = age(float(sv["quand"])) if sv.get("quand") else None
        lignes.append(("vert" if sv.get("ok") and a is not None and a < 30 * 3600 else "rouge", "💾 Sauvegarde chiffrée de la nuit",
                       f"Dernière : {txt_age(a)}" + (f" — {sv.get('taille', 0) // 1024} Ko, copiée sur les ordinateurs (Partage hotels)" if sv.get("ok") else " — pas encore faite")))
        pe = P.lire(P.chemin("etat.json"), {})
        lignes.append(("vert" if not pe.get("problemes") else "orange", "🏨 115 / Département / Préfecture",
                       f"Dernière lecture des e-mails : {html.escape(pe.get('controle', '?'))} — {len(pe.get('creer', []))} réservation(s) à créer, {len(pe.get('actions', []))} date(s) à changer, {len(pe.get('problemes', []))} point(s) à regarder"))
        coul = {"vert": "#2e7d32", "orange": "#e65100", "rouge": "#c62828"}
        nb = {k: sum(1 for l in lignes if l[0] == k) for k in coul}
        tete = ("✅ Tout fonctionne" if not nb["rouge"] and not nb["orange"] else f"⚠️ {nb['rouge']} en panne, {nb['orange']} à surveiller")
        corps = (f'<div class=carte style="background:{coul["vert"] if tete.startswith("✅") else coul["rouge"] if nb["rouge"] else coul["orange"]};color:#fff;font-size:22px;font-weight:700;text-align:center">{tete}</div>'
                 + "".join(f'<div class=carte style="border-left:10px solid {coul[c]}"><b style="font-size:18px">{t}</b><br><small>{d}</small></div>' for c, t, d in lignes)
                 + '<p><small>Chaque morceau se contrôle et se répare tout seul. Vous êtes prévenu par e-mail seulement pour ce qui a besoin de vous. Page mise à jour à chaque ouverture.</small></p>')
        self.envoyer(200, page("🫀 Le Cœur", corps))

    def page_taches(self, m):
        import taches as T
        msg = ""
        if m == "POST":
            f = self.formulaire(); cle = f.get("cle")
            if cle in T.FONCTIONS:
                if f.get("action") == "lancer":
                    t = T.lancer(cle, reglages()); msg = f"<p class={'ok' if t.get('ok') else 'ko'}>{html.escape(t.get('resultat', ''))}</p>"
                elif f.get("action") in ("reel", "essai"):
                    e = T.etat(); e.setdefault(cle, {})["mode"] = f["action"]; T.ecrire(T.FICH, e); msg = "<p class=ok>✅ Mode changé.</p>"
        e = T.etat(); cartes = []
        for cle, titre, quand, heures, defaut in T.TACHES:
            t = e.get(cle, {}); mode = t.get("mode", defaut)
            coul = "#2e7d32" if t.get("ok", True) else "#c62828"
            autre = "essai" if mode == "reel" else "reel"
            cartes.append(f'<div class=carte style="border-left:10px solid {coul}"><b style="font-size:19px">{html.escape(titre)}</b><br>'
                          f'<small>Heures : {", ".join(heures)} · mode <b>{"RÉEL" if mode == "reel" else "ESSAI"}</b></small>'
                          f'<p>Dernier passage : {html.escape(t.get("dernier", "pas encore"))}<br>{html.escape(t.get("resultat", ""))}</p>'
                          f'<form method=post style="display:flex;gap:8px"><input type=hidden name=cle value={cle}>'
                          f'<button name=action value=lancer class="gros" style="margin:0;padding:12px;font-size:16px">▶ Lancer</button>'
                          f'<button name=action value={autre} class="gros gris" style="margin:0;padding:12px;font-size:16px">Passer en {"réel" if autre == "reel" else "essai"}</button></form></div>')
        self.envoyer(200, page("⚙️ Tâches automatiques", msg + "".join(cartes)))

    def page_relances(self, m):
        import relances as RL
        st = RL.lire(RL.FICH, {"factures": {}}); fac = st.setdefault("factures", {}); msg = ""
        if m == "POST":
            f = self.formulaire(); k = f.get("id", "")
            if k in fac:
                if f.get("email") is not None and f.get("email", "").strip(): fac[k]["email"] = f["email"].strip()[:120]
                if f.get("action") in ("relancer", "non"): fac[k]["decision"] = f["action"]
                if f.get("action") == "payee": fac[k]["payee"] = f"payée (dit par Ivo le {date.today():%d/%m})"
                RL.ecrire(RL.FICH, st); msg = "<p class=ok>✅ Enregistré.</p>"
        lignes = sorted(fac.items(), key=lambda x: (x[1].get("payee") is not None, x[1].get("categorie") != "societe", -x[1].get("montant", 0)))
        ouvertes = [(k, e) for k, e in lignes if not e.get("payee")]
        total = sum(e.get("montant", 0) for _, e in ouvertes)
        cartes = [f'<div class=carte><b>{len(ouvertes)} factures pas payées : {total:,.2f} €</b>'.replace(",", " ") +
                  f'<br><small>Dernier contrôle : {html.escape(st.get("controle", "pas encore"))} · Qonto : {"✅ branché" if st.get("qonto") else "❌ pas encore (Réglages n° 5)"}</small></div>']
        petites = [x for x in ouvertes if x[1].get("montant", 0) < 100 and not x[1].get("decision")]
        if petites: cartes.append(f'<div class=carte><small>{len(petites)} petites factures de moins de 100 € (souvent des clients du comptoir) ne sont pas affichées.</small></div>')
        for k, e in ouvertes:
            if (k, e) in petites: continue
            dec = e.get("decision") or "à choisir"
            coul = {"relancer": "#2e7d32", "non": "#999"}.get(dec, "#e65100")
            envois = ", ".join(x[:10] for x in e.get("envois", [])) or "aucune"
            cartes.append(f'<div class=carte style="border-left:10px solid {coul}"><b>{html.escape(e.get("client", ""))}</b><br>'
                          f'{html.escape(e.get("numero", ""))} du {html.escape(e.get("date", ""))} · <b>{e.get("montant", 0):.2f} €</b> · {html.escape(e.get("categorie", ""))}<br>'
                          f'<small>Relance : <b>{html.escape(dec)}</b> · déjà envoyées : {envois}</small>'
                          f'<form method=post><input type=hidden name=id value={k}><input name=email placeholder="e-mail du client" value="{html.escape(e.get("email") or e.get("email_vf") or "")}">'
                          f'<div style="display:flex;gap:6px"><button name=action value=relancer class="gros vert" style="padding:12px;font-size:16px">Relancer</button>'
                          f'<button name=action value=non class="gros gris" style="padding:12px;font-size:16px">Ne pas relancer</button>'
                          f'<button name=action value=payee class="gros gris" style="padding:12px;font-size:16px">Déjà payée</button></div></form></div>')
        self.envoyer(200, page("💶 Relances factures", msg + "".join(cartes)))

    def page_sms(self, m):
        r = reglages(); msg = ""
        if m == "POST":
            f = self.formulaire()
            num = f.get("numero", "").strip(); txt = f.get("texte", "").strip()
            if f.get("essai"): num = "+33660898417"; txt = "Bonjour Ivo, ceci est un SMS d'essai envoyé par le serveur Projet 2027."
            try:
                if f.get("codes"):
                    err = __import__("sms_auto").enregistrer_codes(f)
                    msg = f"<p class=ko>❌ {html.escape(err)}</p>" if err else "<p class=ok>✅ Codes enregistrés. Les SMS partent tout seuls à partir de 14 h.</p>"
                elif f.get("apercu") or f.get("client"):
                    msg = f"<p class=ok>✅ {html.escape(__import__('sms_auto').bouton(f, r))}</p>"
                else:
                    envoyer_sms(r, num, txt); msg =f"<p class=ok>✅ SMS envoyé au {html.escape(num)}.</p>"
            except Exception as e: msg = f"<p class=ko>❌ SMS pas envoyé : {html.escape(str(e))[:200]}</p>"
        etat = ("<p class=ok>✅ httpSMS relié (téléphone " + html.escape(r.get("httpsms_de") or "?") + ")</p>") if r.get("httpsms_cle") else ("<p class=ok>✅ Application reliée</p><p><small>" + sms_diagnostic(r) + "</small></p>") if r.get("sms_login") and r.get("sms_mdp") else "<p class=ko>Application pas encore reliée : voir les Réglages (case 3).</p>"
        if r.get("httpsms_cle"):
            try:
                lignes = "".join(f"<li>{html.escape(str(x.get('created_at',''))[:16].replace('T',' '))} : <b>{html.escape(str(x.get('status','')))}</b> {html.escape(str(x.get('failure_reason') or ''))}</li>" for x in etat_httpsms(r, contact=(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("contact") or ["+33660898417"])[0]))
                tel = "".join(f"<li>{html.escape(str(t.get('phone_number','')))} — dernière activité {html.escape(str(t.get('updated_at',''))[:16].replace('T',' '))} — appli {html.escape(str(t.get('fcm_token') and 'reliée' or 'PAS reliée'))}</li>" for t in etat_telephone_httpsms(r))
                etat += f"<p><small>Téléphones vus par httpSMS :</small></p><ul>{tel or '<li>aucun</li>'}</ul><p><small>Derniers SMS vers ce numéro (Ivo par défaut, sinon ?contact=06…) :</small></p><ul>{lignes or '<li>aucun</li>'}</ul>"
            except Exception as e: etat += f"<p class=ko>État httpSMS illisible : {html.escape(str(e))[:150]}</p>"
        try: auto = __import__("sms_auto").cartes_etranger(r) + __import__("sms_auto").cartes()
        except Exception as e: auto = f"<div class=carte><p class=ko>Clients du jour illisibles : {html.escape(str(e))[:150]}</p></div>"
        corps = ((f"<div class=carte>{msg}</div>" if msg else "") + auto + f'<div class=carte>{etat}<form method=post><input type=hidden name=essai value=1><button class="gros vert">📱 Envoyer un SMS d\'essai à Ivo</button></form></div>'
                 '<div class=carte><h2>Envoyer un SMS</h2><form method=post><label>Numéro</label><input name=numero placeholder="06 12 34 56 78">'
                 '<label>Message</label><textarea name=texte rows=8 style="width:100%;font-size:18px;padding:12px;border:2px solid #ccc;border-radius:12px"></textarea>'
                 '<button class="gros">Envoyer</button></form></div>')
        self.envoyer(200, page("📱 SMS", corps))

    def page_secretaire(self, m):
        liste = lire(ECHEANCES, []); msg = ""
        if m == "POST":
            f = self.formulaire()
            if f.get("fait"):
                for e in liste:
                    if e.get("id") == f["fait"]:
                        suiv = avancer(date.fromisoformat(e["date"]), e.get("repetition", ""))
                        e.setdefault("historique", []).append(date.today().isoformat())
                        if suiv: e["date"] = suiv.isoformat()
                        else: e["termine"] = True
                msg = "<p class=ok>✅ Noté comme fait.</p>"
            elif f.get("titre") and f.get("date"):
                liste.append({"id": secrets.token_hex(4), "date": f["date"], "titre": f["titre"], "detail": f.get("detail", ""), "repetition": f.get("repetition", "")})
                msg = "<p class=ok>✅ Ajouté.</p>"
            ecrire(ECHEANCES, liste)
        auj = date.today(); cartes = []
        for e in sorted([e for e in liste if not e.get("termine")], key=lambda e: e["date"]):
            d = date.fromisoformat(e["date"]); j = (d - auj).days
            if j > 120: continue
            coul = "#c62828" if j < 0 else "#e65100" if j <= 3 else "#f9a825" if j <= 10 else "#2e7d32"
            quand = f"en retard de {-j} j" if j < 0 else "aujourd'hui" if j == 0 else "demain" if j == 1 else f"dans {j} jours"
            rep = {"mensuel": "chaque mois", "fin_mois": "chaque fin de mois", "trimestriel": "chaque trimestre", "annuel": "chaque année"}.get(e.get("repetition", ""), "")
            cartes.append(f'<div class=carte style="border-left:10px solid {coul}"><b style="font-size:19px">{html.escape(e["titre"])}</b><br>'
                          f'<span style="color:{coul};font-weight:700">{d:%d/%m/%Y} · {quand}</span> <small>{rep}</small>'
                          f'<p>{html.escape(e.get("detail", ""))}</p><form method=post><input type=hidden name=fait value="{e["id"]}"><button class="gros vert" style="padding:12px;font-size:17px;margin:0">✅ Fait</button></form></div>')
        ajout = ('<div class=carte><h2>➕ Ajouter une échéance</h2><form method=post><label>Quoi</label><input name=titre><label>Date</label><input name=date type=date><label>Détail</label><input name=detail>'
                 '<label>Répéter</label><select name=repetition style="width:100%;font-size:20px;padding:12px"><option value="">Une seule fois</option><option value=mensuel>Chaque mois</option>'
                 '<option value=fin_mois>Chaque fin de mois</option><option value=trimestriel>Chaque trimestre</option><option value=annuel>Chaque année</option></select>'
                 '<button class="gros vert">Ajouter</button></form></div>')
        cour = lire(os.path.join(DATA, "courrier.json"), [])[-25:][::-1]
        courrier = '<h2>📩 Derniers e-mails administratifs</h2><div class=carte><ul>' + "".join(
            f'<li>{"🔴 " if c.get("urgent") else ""}<b>{html.escape(c["objet"])}</b><br><small>{html.escape(c["de"])} — {html.escape(c["boite"])} — {html.escape(c["date"])}</small></li>' for c in cour) + '</ul></div>' if cour else ""
        self.envoyer(200, page("📅 Secrétaire", msg + courrier + "".join(cartes or ["<div class=carte>Rien dans les 4 prochains mois.</div>"]) + ajout))

    def tests(self, r):
        out = []
        try:
            vf("invoices.json", {"per_page": 1}); out.append("<p class=ok>✅ VosFactures : connecté</p>")
        except Exception as e: out.append(f"<p class=ko>❌ VosFactures : {html.escape(str(e))[:150]}</p>")
        if r.get("gmail_code"):
            try:
                with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
                    s.login(r["gmail_adresse"], r["gmail_code"])
                out.append("<p class=ok>✅ Gmail : connecté</p>")
            except Exception as e: out.append(f"<p class=ko>❌ Gmail : {html.escape(str(e))[:150]}</p>")
        return "".join(out)

    def page_factures(self):
        r = reglages()
        try: liste = factures_recentes()
        except Exception as e:
            return self.envoyer(200, page("Factures 115 et Département", f'<div class=carte><p class=ko>{html.escape(str(e))}</p><a class=gros href=/reglages>Aller aux réglages</a></div>'))
        blocs = []
        for cat, titre in (("115", "115"), ("CD", "Conseil Départemental")):
            try:
                d, fn, l = prevision(cat)
                tot = sum(x.get("total", 0) for x in l)
                tr = "".join(f'<tr><td>{html.escape(str(x.get("chambre") or x.get("erreur")))}</td><td>{x.get("nuits", "")}</td><td>{x.get("total", 0):.2f} €</td><td><small>{html.escape(str(x.get("modele")))}' + (f'<br>🍽️ {html.escape(x["repas_selon"])}' if x.get("repas_selon") else "") + '</small></td></tr>' for x in l)
                blocs.append(f'<div class=carte><h2>Prochaine facturation {titre}</h2><p>Du {d:%d/%m} au {fn:%d/%m} : <b>{sum(1 for x in l if x.get("total"))} factures, {tot:.2f} €</b> (prévision, rien n\'est encore créé)</p><table><tr><th>Chambre</th><th>Nuits</th><th>Total</th><th>Modèle</th></tr>{tr}</table></div>')
            except Exception as e:
                blocs.append(f'<div class=carte><p class=ko>Prévision {titre} : {html.escape(str(e))[:200]}</p></div>')
        for cat, titre in (("115", "115 (Hérisson Bellor)"), ("CD", "Conseil Départemental")):
            lignes = [f for f in liste if categorie(f, r) == cat]
            tot = sum(float(f.get("price_gross") or 0) for f in lignes)
            tr = "".join(f'<tr><td>{html.escape(str(f.get("number")))}</td><td>{html.escape(str(f.get("issue_date")))}</td><td>{html.escape(str(f.get("kind")))}</td><td>{html.escape(str(f.get("price_gross")))} €</td></tr>' for f in lignes)
            blocs.append(f'<div class=carte><h2>{titre}</h2><p>{len(lignes)} factures ces 75 derniers jours — total {tot:,.2f} €</p><table><tr><th>N°</th><th>Date</th><th>Type</th><th>Total</th></tr>{tr}</table></div>'.replace(",", " "))
        self.envoyer(200, page("Factures 115 et Département", "".join(blocs)))

    def api_factures(self):
        # Vue technique pour Claude : structure des factures 115 / CD (sans la cle).
        r = reglages(); out = []
        try:
            for f in factures_recentes():
                c = categorie(f, r)
                if c: out.append({"cat": c, "id": f.get("id"), "number": f.get("number"), "kind": f.get("kind"), "issue_date": f.get("issue_date"),
                                  "buyer_name": f.get("buyer_name"), "client_id": f.get("client_id"), "price_gross": f.get("price_gross"),
                                  "description": f.get("description"), "internal_note": f.get("internal_note"), "status": f.get("status"),
                                  "department_id": f.get("department_id")})
            noms = sorted({f.get("buyer_name") for f in factures_recentes(40) if f.get("buyer_name")})
            self.envoyer(200, json.dumps({"factures": out, "tous_les_clients_40j": noms}, ensure_ascii=False, indent=1), "application/json; charset=utf-8")
        except Exception as e: self.envoyer(200, json.dumps({"erreur": str(e)}), "application/json")

    def page_brut(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        try:
            f = vf(f"invoices/{int(q['id'][0])}.json")
            garde = {k: v for k, v in f.items() if "token" not in k and k not in ("view_url",)}
            self.envoyer(200, json.dumps(garde, ensure_ascii=False, indent=1), "application/json; charset=utf-8")
        except Exception as e: self.envoyer(200, json.dumps({"erreur": str(e)}), "application/json")

if __name__ == "__main__":
    os.makedirs(DATA, exist_ok=True)
    import sys, threading; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import restaurant
    threading.Thread(target=restaurant.boucle_copie, daemon=True).start()
    threading.Thread(target=restaurant.boucle_regroupe, daemon=True).start()
    threading.Thread(target=restaurant.boucle_alertes, daemon=True).start()
    threading.Thread(target=restaurant.boucle_demo, daemon=True).start()
    import passerelle, site_rocade, paiement_qonto, vente_directe
    threading.Thread(target=vente_directe.boucle, args=(reglages,), daemon=True).start()
    import wubook
    threading.Thread(target=wubook.boucle, args=(reglages,), daemon=True).start()
    threading.Thread(target=paiement_qonto.boucle, args=(reglages,), daemon=True).start()
    threading.Thread(target=site_rocade.boucle, daemon=True).start()
    threading.Thread(target=passerelle.boucle, args=(reglages,), daemon=True).start()
    import taches
    threading.Thread(target=taches.boucle, args=(reglages,), daemon=True).start()
    import sms_auto
    threading.Thread(target=sms_auto.boucle_demandes, args=(reglages,), daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8000), App).serve_forever()
