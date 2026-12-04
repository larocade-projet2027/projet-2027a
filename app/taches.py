# Projet 2027 - taches automatiques du serveur (remplacent les taches planifiees de Claude).
# Mode "essai" : le serveur calcule et previent Ivo, sans rien creer ni envoyer aux clients.
# Mode "reel"  : le serveur fait le travail lui-meme. On passe en reel tache par tache, apres verification.
import email, email.header, imaplib, json, os, smtplib, ssl, threading, time, traceback
from datetime import date, datetime, timedelta
from email.mime.text import MIMEText

DATA = "/data"
FICH = os.path.join(DATA, "taches.json")
VUS = os.path.join(DATA, "emails-vus.json")
POUR_IVO = "pic09100@gmail.com"  # boite qu'Ivo lit sur son telephone

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)

def dernier_jour(d): return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)

# (cle, titre, quand(date)->bool, heure "HH:MM", mode par defaut)
TACHES = [
    ("menu", "Contrôle du menu du restaurant (Pamiers)", lambda d: True, ["10:52", "13:52", "17:52", "20:52"], "reel"),
    ("alertes", "Alerte si le serveur a un problème", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(24) for m in (3, 18, 33, 48)], "reel"),
    ("pec", "Contrôle des prises en charge 115 et Département (e-mails)", lambda d: True, ["11:50", "19:50"], "reel"),
    ("secretaire", "Secrétaire du matin (échéances)", lambda d: True, ["07:45"], "reel"),
    ("prepa115", "Factures 115 : préparation", lambda d: d.day in (13, 28), ["10:40"], "essai"),
    ("envoi115", "Factures 115 : envoi à Sabine et Elodie", lambda d: d.day == 15 or d == dernier_jour(d), ["08:45"], "essai"),
    ("prepacd", "Factures Département : préparation", lambda d: d.day == 27, ["11:25"], "essai"),
    ("envoicd", "Factures Département : envoi", lambda d: d == dernier_jour(d), ["09:15"], "essai"),
]

def etat(): return lire(FICH, {})

def envoyer_mail(r, a, objet, texte):
    m = MIMEText(texte, "plain", "utf-8"); m["Subject"] = objet; m["From"] = f"Projet 2027 <{r['gmail_adresse']}>"; m["To"] = a
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(r["gmail_adresse"], r["gmail_code"]); s.send_message(m)

def dec(v):
    out = ""
    for t, enc in email.header.decode_header(v or ""):
        out += t.decode(enc or "utf-8", "replace") if isinstance(t, bytes) else t
    return out

def mails_recents(r, jours=3):
    """E-mails du 115 et du Departement des derniers jours (boite comptabilite.larocade, lecture seule)."""
    res = []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")  # dossier "Tous les messages"
        M.select(tous, readonly=True)
        depuis = (date.today() - timedelta(days=jours)).strftime("%d-%b-%Y")
        for qui in ("herissonbellor.fr", "siao115", "dk.hb@wanadoo.fr", "ariege.fr"):
            typ, ids = M.search(None, f'(SINCE {depuis} FROM "{qui}")')
            for i in (ids[0].split() if ids and ids[0] else []):
                typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID SUBJECT FROM DATE)])")
                h = email.message_from_bytes(d[0][1])
                res.append({"id": h.get("Message-ID", ""), "objet": dec(h.get("Subject")), "de": dec(h.get("From")), "date": h.get("Date", ""),
                            "organisme": "Département" if "ariege" in qui else "115"})
    vu = set(); uniq = []
    for m in res:
        if m["id"] not in vu: vu.add(m["id"]); uniq.append(m)
    return uniq

MOTS_ARRET = ("arrêt", "arret", "fin de prise", "exclusion", "annul", "départ", "depart", "fin de pec")
MOTS_NOUV = ("oriente", "orientation", "réservation du", "reservation du", "prise en charge", "pec", "prolong", "renouvel")

def tache_pec(r, mode):
    vus = set(lire(VUS, [])); nouveaux = [m for m in mails_recents(r) if m["id"] not in vus]
    if not nouveaux: return "Aucun nouvel e-mail du 115 ou du Département."
    lignes = []
    for m in nouveaux:
        o = m["objet"].lower()
        genre = "⛔ ARRÊT / FIN ?" if any(x in o for x in MOTS_ARRET) else "🆕 Prise en charge / prolongation" if any(x in o for x in MOTS_NOUV) else "✉️ Autre"
        lignes.append(f"- {genre} — {m['organisme']} — {m['objet']} ({m['date'][:16]})")
    envoyer_mail(r, POUR_IVO, f"Projet 2027 : {len(nouveaux)} nouvel(s) e-mail(s) du 115 / Département",
                 "Bonjour Ivo,\n\nNouveaux e-mails reçus sur comptabilite.larocade@gmail.com :\n\n" + "\n".join(lignes) +
                 "\n\nPensez à vérifier les dates dans Amenitiz (arrivées, prolongations, départs).\n\nLe serveur Projet 2027")
    ecrire(VUS, list(vus | {m["id"] for m in nouveaux})[-2000:])
    return f"{len(nouveaux)} nouvel(s) e-mail(s) signalé(s) à Ivo."

def tache_secretaire(r, mode):
    ech = lire(os.path.join(DATA, "echeances.json"), []); auj = date.today()
    proches = sorted([e for e in ech if not e.get("termine") and (date.fromisoformat(e["date"]) - auj).days <= 7], key=lambda e: e["date"])
    if not proches: return "Rien dans les 7 jours."
    txt = "\n".join(("⚠️ EN RETARD — " if date.fromisoformat(e["date"]) < auj else "") + f"{date.fromisoformat(e['date']):%d/%m} : {e['titre']}" for e in proches)
    envoyer_mail(r, POUR_IVO, f"Projet 2027 : vos échéances ({len(proches)})", f"Bonjour Ivo,\n\nCette semaine :\n\n{txt}\n\nDétail et bouton « Fait » : https://200-234-73-222.sslip.io/secretaire\n\nLe serveur Projet 2027")
    return f"{len(proches)} échéance(s) envoyée(s) à Ivo."

def tache_prevision(cat):
    def f(r, mode):
        import app as A
        d, fn, l = A.prevision(cat); tot = sum(x.get("total", 0) for x in l)
        detail = "\n".join(f"- {x.get('chambre')} : {x.get('nuits')} nuits, {x.get('total', 0):.2f} € (modèle {x.get('modele')})" for x in l)
        nom = "115" if cat == "115" else "Conseil Départemental"
        if mode == "essai":
            envoyer_mail(r, POUR_IVO, f"Projet 2027 (essai) : factures {nom} du {d:%d/%m} au {fn:%d/%m}",
                         f"Bonjour Ivo,\n\nCe que le serveur préparerait (rien n'est créé, c'est un essai à comparer avec la préparation habituelle) :\n\n{detail}\n\nTotal : {tot:.2f} €\n\nLe serveur Projet 2027")
        return f"{len(l)} factures prévues, {tot:.2f} € ({mode})."
    return f

def tache_envoi_essai(nom):
    def f(r, mode): return f"Envoi {nom} : mode essai, rien envoyé (l'ancienne tâche de Claude s'en charge encore)."
    return f

PAMIERS = "https://desktop-k6p91ar.tail8b5064.ts.net"
INCIDENTS = os.path.join(DATA, "incidents.json")

def lire_url(url, timeout=20):
    import urllib.request, urllib.error
    try:
        with urllib.request.urlopen(url, timeout=timeout) as h: return h.status, h.read()
    except urllib.error.HTTPError as x: return x.code, b""

def verifier_menu():
    """Memes verifications que l'ancien controle de Claude, faites par le serveur."""
    pb = []
    for essai in range(2):
        pb = []
        try:
            c, b = lire_url(PAMIERS + "/api/info")
            if c != 200 or b"restaurant" not in b: pb.append("le menu de Pamiers ne répond pas (/api/info)")
            c, b = lire_url(PAMIERS + "/menu.json")
            m = json.loads(b) if c == 200 else {}
            if not m.get("categories"): pb.append("la carte de Pamiers est vide ou illisible")
            c, b = lire_url(PAMIERS + "/?table=1")
            if c != 200 or b"<html" not in b.lower(): pb.append("la page des clients (table 1) ne s'affiche pas")
            c, b = lire_url(PAMIERS + "/gestion")
            if c == 200: pb.append("ALERTE SÉCURITÉ : la page de gestion de la carte est ouverte sur internet")
        except Exception as x:
            pb.append(f"le menu de Pamiers ne répond pas ({str(x)[:60]})")
        if not pb: break
        time.sleep(60)
    nb = sum(len([i for i in c["items"] if not i.get("hidden")]) for c in m.get("categories", [])) if not pb else 0
    return pb, nb

def tache_menu(r, mode):
    pb, nb = verifier_menu()
    signaler("menu", pb, r, "Menu du restaurant La Rocade",
             "Que faire : vérifier que l'ordinateur de Pamiers est allumé et qu'internet marche (sinon redémarrer la box de la Fibre 1, puis l'ordinateur).")
    return "⚠️ " + " ; ".join(pb) if pb else f"✅ Menu La Rocade OK — {nb} articles"

def signaler(cle, problemes, r, sujet, conseil=""):
    """Previent Ivo UNE fois quand un probleme apparait, et une fois quand il est regle."""
    inc = lire(INCIDENTS, {}); avant = inc.get(cle, [])
    if problemes and problemes != avant:
        envoyer_mail(r, POUR_IVO, f"⚠️ Projet 2027 : {sujet}", "Bonjour Ivo,\n\n" + "\n".join("- " + p for p in problemes) + f"\n\n{conseil}\n\nLe serveur Projet 2027")
    elif not problemes and avant:
        envoyer_mail(r, POUR_IVO, f"✅ Projet 2027 : {sujet} — c'est réglé", "Bonjour Ivo,\n\nLe problème signalé est réglé. Tout remarche.\n\nLe serveur Projet 2027")
    inc[cle] = problemes; ecrire(INCIDENTS, inc)

def tache_alertes(r, mode):
    e = lire(os.path.join(DATA, "etat.json"), {})
    pb = [p for p in e.get("problemes", []) if "Pamiers" not in p]  # le menu de Pamiers a sa propre alerte
    signaler("serveur", pb, r, "le serveur signale un problème", "Le serveur essaie de réparer tout seul. Claude regardera au prochain contrôle.")
    return "⚠️ " + " ; ".join(pb) if pb else "✅ Rien à signaler"

FONCTIONS = {"menu": tache_menu, "alertes": tache_alertes, "pec": tache_pec, "secretaire": tache_secretaire, "prepa115": tache_prevision("115"), "prepacd": tache_prevision("CD"),
             "envoi115": tache_envoi_essai("115"), "envoicd": tache_envoi_essai("Département")}

def lancer(cle, r):
    e = etat(); t = e.setdefault(cle, {}); mode = t.get("mode") or next(x[4] for x in TACHES if x[0] == cle)
    try:
        if not r.get("gmail_code"): raise RuntimeError("code Gmail absent dans les Réglages")
        res = FONCTIONS[cle](r, mode); t.update(dernier=datetime.now().strftime("%d/%m %H:%M"), resultat=res, ok=True)
    except Exception as x:
        t.update(dernier=datetime.now().strftime("%d/%m %H:%M"), resultat=f"ERREUR : {str(x)[:200]}", ok=False)
        try: envoyer_mail(r, POUR_IVO, "⚠️ Projet 2027 : une tâche a échoué", f"La tâche « {cle} » a échoué : {x}\nElle sera réessayée automatiquement.")
        except Exception: pass
    t["mode"] = mode; e[cle] = t; ecrire(FICH, e); return t

def boucle(reglages):
    while True:
        try:
            maint = datetime.now(); hm = maint.strftime("%H:%M"); e = etat()
            for cle, titre, quand, heures, _ in TACHES:
                t = e.get(cle, {}); deja = t.get("fait_le") == f"{maint:%Y-%m-%d} {hm}"
                rate = (not t.get("ok", True)) and t.get("reessai_le") != f"{maint:%Y-%m-%d %H}"  # 1 nouvel essai par heure en cas d'echec
                if quand(maint.date()) and hm in heures and not deja:
                    t = lancer(cle, reglages()); t["fait_le"] = f"{maint:%Y-%m-%d} {hm}"; e = etat(); e[cle] = t; ecrire(FICH, e)
                elif rate and quand(maint.date()) and maint.minute == 5:
                    t = lancer(cle, reglages()); t["reessai_le"] = f"{maint:%Y-%m-%d %H}"; e = etat(); e[cle] = t; ecrire(FICH, e)
        except Exception: traceback.print_exc()
        time.sleep(30)
