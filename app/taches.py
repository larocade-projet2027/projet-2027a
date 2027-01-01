# Projet 2027 - taches automatiques du serveur (remplacent les taches planifiees de Claude).
# Mode "essai" : le serveur calcule et previent Ivo, sans rien creer ni envoyer aux clients.
# Mode "reel"  : le serveur fait le travail lui-meme. On passe en reel tache par tache, apres verification.
import email, email.header, email.utils, imaplib, re, json, os, smtplib, ssl, threading, time, traceback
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
    ("pec", "115 / Département / Préfecture : e-mails lus, réservations créées et dates changées dans Amenitiz (toutes les 15 min)", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(7, 23) for m in (5, 20, 35, 50)], "reel"),
    ("secretaire", "Secrétaire du matin (échéances)", lambda d: True, ["07:45"], "reel"),
    ("prepa115", "Factures 115 : préparation", lambda d: d.day in (13, 28), ["10:40"], "essai"),
    ("envoi115", "Factures 115 : faites et envoyées par le Cœur à Sabine et Élodie (un seul PDF)", lambda d: d.day == 15 or d == dernier_jour(d), ["08:20"], "reel"),
    ("prepacd", "Factures Département : préparation", lambda d: d.day == 27, ["11:25"], "essai"),
    ("envoicd", "Factures Département : envoi", lambda d: d == dernier_jour(d), ["09:15"], "essai"),
    ("veille", "Surveillance des réponses attendues (Sandra / Chorus Pro…)", lambda d: True, [f"{h:02d}:23" for h in range(8, 22)], "reel"),
    # 28/12/2026 : remplace « soiree » (Soiree etape a 20 h 52) : toutes les factures du jour, toutes les 5 min
    ("factures", "Factures des clients de La Rocade : le Cœur vérifie avant 14 h que tout est prêt, puis contrôle chaque facture toutes les 5 min", lambda d: True, ["13:30", "13:45"] + [f"{h:02d}:{m:02d}" for h in range(14, 24) for m in range(2, 60, 5)], "reel"),
    ("courrier", "Secrétaire : toutes les boîtes mail, tri et rapport des e-mails intéressants (toutes les heures 8 h-20 h + 2 fois la nuit)", lambda d: True, [f"{h:02d}:30" for h in range(8, 21)] + ["01:30", "04:30"], "reel"),
    ("collecte", "Collecteur 2027 : relève des boîtes (toutes les 15 minutes)", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(24) for m in (11, 26, 41, 56)], "reel"),
    ("agoda", "Agoda → Amenitiz : chaque e-mail de réservation Agoda lu et la réservation créée dans Amenitiz par le robot (toutes les 15 min)", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(24) for m in (2, 17, 32, 47)], "reel"),
    ("relances", "Relances des factures impayées (Qonto + e-mails aux clients)", lambda d: d.weekday() < 5, ["10:17"], "essai"),
    ("cles", "Coffre des codes (VosFactures, Gmail) : contrôle et réparation", lambda d: True, [f"{h:02d}:07" for h in range(24)], "reel"),
    ("robotcodes", "Robot des codes des chambres prêt (ordinateur de La Rocade allumé, robot installé)", lambda d: True, ["08:07", "20:47"], "reel"),
    ("prospection", "Prospection entreprises La Rocade : 1er e-mail, relances du 11/01 et du 02/02/2027, réponses surveillées", lambda d: True, ["09:35", "14:35"], "reel"),
    ("codes", "Codes des chambres (Lock Manager) faits et imprimés le lundi et le vendredi (robot relancé si besoin)", lambda d: d.weekday() in (0, 4), ["09:50", "10:25", "11:10", "11:50", "13:50"], "reel"),
    ("telsms", "Téléphone SMS de l'hôtel (httpSMS) : relié, allumé, SMS bien partis — contrôle 4 fois par jour", lambda d: True, ["08:57", "12:57", "17:57", "19:42"], "reel"),
    ("smsclients", "SMS aux clients du jour (chambre, code, infos) : envoi à partir de 14 h, contrôle dès 9 h", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(9, 24) for m in (4, 14, 24, 34, 44, 54)], "reel"),
    ("gmx", "Boîtes GMX lues directement par le Cœur, sans ordinateur (toutes les 15 min) + secours d'envoi des factures 115", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(24) for m in range(0, 60, 5)], "reel"),
    ("impressions", "Imprimante Rocade : e-mails « IMPRIMANTE ROCADE » lus et PDF imprimés sur la Brother de Pamiers (toutes les 2 min)", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(24) for m in range(1, 60, 2)], "reel"),
    ("resaivo", "Réservations dictées à Claude : créées dans Amenitiz par le robot (toutes les 2 min)", lambda d: True, [f"{h:02d}:{m:02d}" for h in range(24) for m in range(0, 60, 2)], "reel"),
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
    import pec as P
    e = P.controler(r)
    return f"{len(e['nouveaux_mails'])} nouvel(s) e-mail(s), {len(e['actions'])} date(s) à changer, {len(e['problemes'])} point(s) — " + P.prevenir(r, e, envoyer_mail, POUR_IVO)

def ancienne_tache_pec(r, mode):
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
        return f"{sum(1 for x in l if x.get('total'))} factures prévues, {tot:.2f} € ({mode})."
    return f

def tache_envoi115(r, mode):
    # Decision d'Ivo du 15/12/2026 : le Coeur fait et envoie lui-meme les factures 115 (voir facturation115.py).
    import facturation115 as F
    return F.tache(r, mode, envoyer_mail, POUR_IVO)

# Taches passees en vrai par decision d'Ivo : le mode garde dans l'etat (ancien « essai ») ne compte plus.
MODES_FORCES = {"envoi115": "reel"}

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
    fixe = lambda l: [re.sub(r"\d+ min\b", "", x) for x in l]  # « depuis 602 min » change a chaque passage : pas un nouveau probleme
    if problemes and fixe(problemes) != fixe(avant):
        envoyer_mail(r, POUR_IVO, f"⚠️ Projet 2027 : {sujet}", "Bonjour Ivo,\n\n" + "\n".join("- " + p for p in problemes) + f"\n\n{conseil}\n\nLe serveur Projet 2027")
    elif not problemes and avant:
        envoyer_mail(r, POUR_IVO, f"✅ Projet 2027 : {sujet} — c'est réglé", "Bonjour Ivo,\n\nLe problème signalé est réglé. Tout remarche.\n\nLe serveur Projet 2027")
    inc[cle] = problemes; ecrire(INCIDENTS, inc)

def tache_alertes(r, mode):
    e = lire(os.path.join(DATA, "etat.json"), {})
    pb = [p for p in e.get("problemes", []) if "Pamiers" not in p]  # le menu de Pamiers a sa propre alerte
    signaler("serveur", pb, r, "le serveur signale un problème", "Le serveur essaie de réparer tout seul. Claude regardera au prochain contrôle.")
    return "⚠️ " + " ; ".join(pb) if pb else "✅ Rien à signaler"

# ---------- Surveillance des reponses attendues (remplace les taches de Claude) ----------
# Boite lue : comptabilite.larocade (les reponses des envois de l'hotel arrivent la).
VEILLES = [
    {"cle": "sandra", "titre": "Sandra a répondu (Chorus Pro : identifiants du Département et de la DRAAF)", "depuis": "19-Nov-2026",
     "de": ["maisonduhautsalat.fr"], "objet": ["Chorus Pro"]},
]
VEILLES_ETAT = os.path.join(DATA, "veilles.json")

def tache_veille(r, mode):
    st = lire(VEILLES_ETAT, {}); actives = [v for v in VEILLES if not st.get(v["cle"], {}).get("trouve")]
    if not actives: return "Toutes les réponses attendues sont arrivées."
    out = []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")
        M.select(tous, readonly=True)
        for v in actives:
            trouves = []
            for crit in [f'FROM "{x}"' for x in v.get("de", [])] + [f'SUBJECT "{x}"' for x in v.get("objet", [])]:
                typ, ids = M.search(None, f'(SINCE {v["depuis"]} {crit})')
                for i in (ids[0].split() if ids and ids[0] else []):
                    typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])")
                    h = email.message_from_bytes(d[0][1]); de = dec(h.get("From"))
                    if r["gmail_adresse"].lower() in de.lower() or "rocade" in de.lower(): continue  # nos propres envois
                    trouves.append(f"{dec(h.get('Subject'))} — de {de} ({h.get('Date', '')[:22]})")
            if trouves:
                envoyer_mail(r, POUR_IVO, f"✅ Projet 2027 : {v['titre']}",
                             "Bonjour Ivo,\n\nLa réponse attendue est arrivée dans la boîte comptabilite.larocade@gmail.com :\n\n" + "\n".join("- " + t for t in trouves[:5]) +
                             "\n\nOuvrez-la pour la lire. Si elle contient un mot de passe, ne le recopiez nulle part.\nPour la suite (dépôt sur Chorus Pro), dites-le à Claude.\n\nLe serveur Projet 2027")
                st[v["cle"]] = {"trouve": datetime.now().strftime("%d/%m/%Y %H:%M")}; out.append(v["cle"] + " : réponse arrivée, Ivo prévenu")
            else: out.append(v["cle"] + " : pas encore de réponse")
    ecrire(VEILLES_ETAT, st); return " ; ".join(out)

# ---------- Factures Soiree etape et societes (remplace la tache de Claude) ----------
# Les arrivees du jour sont envoyees par le pont de l'ordinateur de Pamiers (page d'accueil, sans telephone ni e-mail).
import re, unicodedata
def sans_accents(t): return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")
def montant(t):
    try: return round(float(str(t).replace("€", "").replace("\u202f", "").replace(" ", "").replace(",", ".")), 2)
    except Exception: return None

def a_facturer(a, auj):
    if a.get("arrivee") != auj.strftime("%d/%m/%Y"): return False
    c = sans_accents(a.get("commentaire", "")); n = sans_accents(a.get("nom", "") + " " + a.get("entreprise", ""))
    if re.search(r"facture sandra|\b115\b|conseil|consej|departemental|\bcd\b", c + " " + n): return False
    return bool(re.search(r"soiree.?etape|\bse\b", c)) or bool((a.get("entreprise") or "").strip())

def chambre_de(c):
    m = re.search(r"\b(1\d\d)\b", c or ""); return m.group(1) if m else None

def tache_soiree(r, mode):
    import app as A
    sys_r = os.path.join(DATA, "restaurant", "arrivees.json"); d = lire(sys_r, {})
    if not d.get("recu") or time.time() - d["recu"] > 3 * 3600:
        signaler("soiree_pamiers", ["Pas de nouvelles de la page d'accueil de Pamiers depuis plus de 3 heures : impossible de vérifier les factures Soirée étape."], r,
                 "factures Soirée étape", "Que faire : vérifier que l'ordinateur de Pamiers est allumé.")
        return "⚠️ pas de données de Pamiers"
    signaler("soiree_pamiers", [], r, "factures Soirée étape")
    auj = date.today(); liste = [a for a in d.get("arrivees", []) if a_facturer(a, auj)]
    if not liste: return "Aucune arrivée Soirée étape / société aujourd'hui."
    # Meme lecture que les autres taches (sans filtre department_id cote VosFactures, qui renvoyait 401 le 07/12) ; tri local par departement
    factures = A.factures_recentes(2)
    du_jour = [f for f in factures if f.get("issue_date") == auj.isoformat() and f.get("kind") in ("vat", "proforma")
               and str(f.get("department_id") or "1130838") == "1130838"]
    def trouvee(a):
        ch = chambre_de(a.get("commentaire")); tot = montant(a.get("total"))
        for f in du_jour:
            texte = sans_accents(" ".join(str(f.get(k) or "") for k in ("buyer_name", "title", "description", "positions")))
            nom_ok = any(x and sans_accents(x) in texte for x in (a.get("entreprise"), a.get("nom")))
            ch_ok = bool(ch) and ch in texte
            if (nom_ok or ch_ok) and (tot is None or montant(f.get("price_gross")) == tot): return True
        return False
    st = lire(os.path.join(DATA, "soiree.json"), {}); jour = auj.isoformat()
    if st.get("jour") != jour: st = {"jour": jour, "force": [], "signale": []}
    manquent = [a for a in liste if not trouvee(a)]; msgs = []
    for a in manquent:
        qui = (a.get("nom") or "") + (f" ({a['entreprise']})" if a.get("entreprise") else "")
        ch = chambre_de(a.get("commentaire"))
        if not ch:
            if a["id"] not in st["signale"]:
                msgs.append(f"- {qui} est arrivé(e) aujourd'hui, mais il n'y a pas de n° de chambre dans le commentaire : la facture n'est pas faite. Écrivez le n° de chambre dans le commentaire sur la page d'accueil.")
                st["signale"].append(a["id"])
        elif a["id"] not in st["force"]:
            q = lire(os.path.join(DATA, "restaurant", "vf_forcer.json"), []); q.append(a["id"]); ecrire(os.path.join(DATA, "restaurant", "vf_forcer.json"), q)
            st["force"].append(a["id"])  # le pont demande au logiciel de Pamiers de faire la facture ; verification a 21 h 12
        elif a["id"] not in st["signale"]:
            msgs.append(f"- {qui}, chambre {ch} : facture pas encore faite dans VosFactures.")
            st["signale"].append(a["id"])
    ecrire(os.path.join(DATA, "soiree.json"), st)
    if msgs:
        envoyer_mail(r, POUR_IVO, "⚠️ Projet 2027 : facture(s) Soirée étape / société manquante(s)", "Bonjour Ivo,\n\n" + "\n".join(msgs) + "\n\nLe serveur Projet 2027")
    return f"{len(liste)} arrivée(s) à facturer, {len(manquent)} sans facture" + (f", Ivo prévenu" if msgs else "")

# ---------- Secretaire : e-mails administratifs de toutes les boites lisibles ----------
ADMIN_DE = ["impots.gouv", "dgfip", "urssaf", "tese", "qonto", "caisse-epargne", "caisseepargne", "keobiz", "schindler", "chorus", "taxesejour",
            "mairie", "ville-", "allianz", "axa", "maaf", "macif", "groupama", "generali", "msa.fr", "ameli", "pole-emploi", "francetravail", "inpi", "infogreffe", "banque"]
ADMIN_OBJET = r"imp[oô]t|urssaf|tese|tva|cfe|taxe|[ée]ch[ée]ance|relance|mise en demeure|rappel|pr[ée]l[èe]vement|impay|retard|d[ée]claration|amende|contravention|r[ée]siliation|devis|facture impay|avis d|assurance|sinistre|huissier|recommand"
PUB = r"newsletter|promo|offre sp[ée]ciale|webinar|d[ée]couvrez|black friday|soldes|unsubscribe"

# Adresses deja recopiees par redirection vers comptabilite.larocade : pas besoin de mot de passe
REDIRIGEES = {"contact@groupe-hotelier-sud.fr"}

def boites(r):
    """comptabilite.larocade (code des Reglages) + les autres boites dont Ivo a mis le code (adresse code ; adresse code)."""
    b = [(r["gmail_adresse"], r["gmail_code"])]  # (Gmail : imap.gmail.com ; autres domaines : voir hote_imap)
    for morceau in (r.get("autres_boites") or "").replace("\n", ";").split(";"):
        x = morceau.strip().split(None, 1)
        if len(x) == 2 and "@" in x[0] and x[1].strip() not in ("-", "\u2013", "\u2014") and x[0].lower() not in REDIRIGEES:
            a = x[0].lower(); b.append((a, x[1].replace(" ", "") if a.endswith(("@gmail.com", "@googlemail.com")) else x[1].strip()))
    return b

GMX_ATTENTE = os.path.join(DATA, "gmx-attente.json")

def recevoir_gmx(boite, brut):
    """Decoupe la reponse IMAP (FETCH des en-tetes) envoyee par le pont et garde les e-mails a traiter."""
    brut = brut.replace("\r\n", "\n")
    blocs = re.split(r"\n\* \d+ FETCH[^\n]*\{\d+\}\n", "\n" + brut)[1:]
    items = []
    for b in blocs:
        entete = b.split("\n\n")[0]
        h = email.message_from_string(entete)
        mid = (h.get("Message-ID") or "").strip() or (dec(h.get("Subject")) + h.get("Date", ""))
        items.append({"id": mid, "boite": boite, "de": dec(h.get("From"))[:120], "objet": dec(h.get("Subject"))[:200], "date": (h.get("Date") or "")[:22]})
    return garder_gmx(items)

VERROU_GMX = threading.Lock()  # 26/12/2026 : le pont ET le Coeur (gmx.py) remplissent la meme liste
def garder_gmx(items):
    """Ajoute les e-mails GMX pas encore connus (jamais deux fois le meme)."""
    with VERROU_GMX:
        att = lire(GMX_ATTENTE, []); ids = {a["id"] for a in att}; n = 0
        for x in items:
            if x["id"] in ids: continue
            ids.add(x["id"]); att.append(x); n += 1
        if n: ecrire(GMX_ATTENTE, att[-3000:])
    return n

def hote_imap(adresse):
    d = adresse.split("@")[-1].lower()
    if d in ("gmail.com", "googlemail.com"): return "imap.gmail.com"
    if "gmx" in d: return "imap.gmx.net"
    return "mail.infomaniak.com"  # adresse unique a notre nom de domaine (Infomaniak)

# E-mail « interessant » pour le rapport d'Ivo (12/12/2026) : tout sauf la publicite, les notifications automatiques
# sans importance et les rapports du serveur lui-meme. Classe par categorie (urgent, 115/Departement, administratif, factures...).
QONTO_FAIT = r"vous avez effectu[ée] un paiement|a [ée]t[ée] effectu[ée]|virement ex[ée]cut[ée]|virements du jour|pr[ée]-?autorisation|relev[ée].*disponible|paiement par carte|carte a [ée]t[ée] (d[ée]bit|utilis)"
QONTO_PUB_DE = r"hello@qonto|info\.qonto|creation@(info\.)?qonto|newsletter"
PUB_DE = r"brevosend|sendinblue|mailchimp|@news\.|@nl\.|@mail\.|@e\.|@em\.|@email\.|members\.|newsletter|hello@|team@|marketing|facebookmail|friendsuggestion|info@be\.|info@news|@info\.(?!darty)|strategie-hotel|quechoisir|netflix|perplexity|partypoker|desigual|panajou|gefradis|chez-vous\.info|legalvision"
PUB_OBJ_PLUS = r"webinaire|masterclass|no[eë]l|cadeaux?|nouveaut[ée]s|hebdo|appel aux dons|t'attend|offert|essayez|raisons de passer|d[ée]couvr|conditions d'utilisation|bon plan|jeu concours|ne manquez|derni[eè]re chance|carte ultra|carte voyage|cr[ée]ez votre soci[ée]t[ée]|soci[ée]t[ée] cr[ée][ée]e|statuts en moins"
SANS_INTERET_DE = r"no-?reply|noreply|notification|newsletter|mailer-daemon|ne-pas-repondre|donotreply|marketing|news@|info@.*(promo|offre)"
def interessant(de, objet, boite, date_):
    import collecteur as C
    de_n, obj_n = (de or "").lower(), (objet or "").lower()
    if "comptabilite.larocade" in de_n and "projet 2027" in obj_n: return None  # nos propres rapports
    urgent0 = bool(re.search(r"mise en demeure|relance|impay|huissier|dernier rappel|retard de paiement|refus", obj_n))
    # Regle d'Ivo (12/12/2026) : pas les paiements Qonto deja faits ni la publicite Qonto ; garder ce qui VA arriver
    # (prelevements a venir, echeances) et l'argent qui arrive.
    if "qonto" in de_n:
        if re.search(QONTO_PUB_DE, de_n): return None
        if re.search(QONTO_FAIT, obj_n): return None
    if not urgent0 and (re.search(PUB, obj_n) or re.search(PUB_OBJ_PLUS, obj_n) or re.search(PUB_DE, de_n)): return None
    cat = C.classer(de or "", objet or "")
    urgent = bool(re.search(r"mise en demeure|relance|impay|huissier|dernier rappel|retard|refus", obj_n))
    if cat == "pub" and not urgent: return None
    if any(x in de_n for x in ADMIN_DE) or re.search(ADMIN_OBJET, obj_n): cat = "urgent" if urgent else ("admin" if cat in ("autres", "resa", "pub") else cat)
    elif cat == "resa" and not re.search(r"annul|litige|plainte|r[ée]clamation|paiement refus|carte refus", obj_n): return None
    elif cat == "autres" and re.search(SANS_INTERET_DE, de_n): return None
    return {"boite": boite, "de": (de or "")[:80], "objet": (objet or "")[:150], "date": (date_ or "")[:22], "urgent": urgent, "cat": "urgent" if urgent else cat}

# ---------- Boites Gmail lues par l'extension Chrome de l'hotel (12/12/2026, sans code) ----------
GMAIL_CHROME = os.path.join(DATA, "gmail-chrome.json")
def recevoir_gmail_chrome(boites_recues):
    """L'extension envoie, pour chaque compte Gmail ouvert dans Chrome, les e-mails non lus (titre, expediteur, debut du texte)."""
    att = lire(GMAIL_CHROME, []); ids = {a["id"] for a in att}; n = 0
    etat = {}
    for b in boites_recues[:12]:
        adr = str(b.get("boite") or "").lower()[:80]
        if "@" not in adr: continue
        etat[adr] = len(b.get("items") or [])
        for it in (b.get("items") or [])[:40]:
            mid = str(it.get("id") or "")[:200] or (adr + str(it.get("objet")) + str(it.get("date")))
            if mid in ids: continue
            try: d = email.utils.format_datetime(datetime.fromisoformat(str(it.get("date", "")).replace("Z", "+00:00")))
            except Exception: d = ""
            nom, de = str(it.get("de_nom") or "")[:60], str(it.get("de") or "")[:80]
            att.append({"id": mid, "boite": adr, "de": (f"{nom} <{de}>" if nom else de), "objet": str(it.get("objet") or "")[:200], "date": d,
                        "extrait": str(it.get("resume") or "")[:300]})
            ids.add(mid); n += 1
    ecrire(GMAIL_CHROME, att[-3000:])
    ecrire(os.path.join(DATA, "gmail-chrome-etat.json"), {"quand": datetime.now().strftime("%d/%m %H:%M"), "boites": etat})
    return n

def tache_courrier(r, mode):
    import collecteur as C
    vus = set(lire(os.path.join(DATA, "courrier-vus.json"), [])); premier = not vus
    trouves, erreurs, tous = [], [], []
    depuis = (date.today() - timedelta(days=2)).strftime("%d-%b-%Y")
    for adresse, code in boites(r):
        try:
            with imaplib.IMAP4_SSL(hote_imap(adresse), timeout=30) as M:
                M.login(adresse, code); M.select("INBOX", readonly=True)
                typ, ids = M.search(None, f"(SINCE {depuis})")
                for i in (ids[0].split() if ids and ids[0] else [])[-300:]:
                    typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID SUBJECT FROM DATE)])")
                    h = email.message_from_bytes(d[0][1]); mid = h.get("Message-ID", "") or f"{adresse}-{i}"
                    if mid in vus: continue
                    vus.add(mid); de = dec(h.get("From")).lower(); obj = dec(h.get("Subject"))
                    tous.append({"id": mid, "boite": adresse, "de": dec(h.get("From"))[:120], "objet": obj[:200], "date": (h.get("Date") or "")[:31]})
                    t = interessant(dec(h.get("From")), obj, adresse, h.get("Date", ""))
                    if t: trouves.append(t)
        except Exception as x: erreurs.append(f"{adresse} : {str(x)[:80]}")
    avec_code = {a for a, _ in boites(r)}
    init_f = os.path.join(DATA, "gmail-chrome-init.json"); init = set(lire(init_f, []))
    for g in lire(GMAIL_CHROME, []):
        if g["id"] in vus or g["boite"] in avec_code: continue  # deja lue avec son code
        vus.add(g["id"]); tous.append({k: g[k] for k in ("id", "boite", "de", "objet", "date")})
        if g["boite"] not in init: continue  # 1re lecture d'une boite : les anciens non-lus ne font pas de rapport
        t = interessant(g["de"], g["objet"], g["boite"], g["date"])
        if t: trouves.append(t)
    ecrire(init_f, sorted(init | {g["boite"] for g in lire(GMAIL_CHROME, [])}))
    for g in lire(GMX_ATTENTE, []):
        if g["id"] in vus: continue
        vus.add(g["id"])
        t = interessant(g["de"], g["objet"], g["boite"], g["date"])
        if t: trouves.append(t)
    ecrire(os.path.join(DATA, "courrier-vus.json"), list(vus)[-20000:])
    C.ajouter_gmail(tous)
    hist = lire(os.path.join(DATA, "courrier.json"), []); hist = (hist + trouves)[-500:]; ecrire(os.path.join(DATA, "courrier.json"), hist)
    if trouves and not premier:
        ordre = ["urgent", "social", "admin", "factures", "resa", "autres"]; blocs = []
        for cat in ordre:
            lst = [t for t in trouves if t["cat"] == cat]
            if lst: blocs.append(C.NOMS.get(cat, cat) + "\n" + "\n".join(("🔴 " if t["urgent"] else "- ") + f"{t['objet']} — de {t['de']} (boîte {t['boite']})" for t in lst))
        envoyer_mail(r, POUR_IVO, f"Projet 2027 : {len(trouves)} nouvel(s) e-mail(s) à voir" + (" — dont URGENT" if any(t["urgent"] for t in trouves) else ""),
                     "Bonjour Ivo,\n\nNouveaux e-mails intéressants, triés :\n\n" + "\n\n".join(blocs) +
                     "\n\nTout le courrier trié : https://200-234-73-222.sslip.io/collecteur\nAjoutez une échéance si besoin : https://200-234-73-222.sslip.io/secretaire\n\nLe serveur Projet 2027")
    if erreurs: signaler("courrier", erreurs, r, "une boîte mail ne s'ouvre plus", "Le code Gmail spécial de cette boîte a peut-être été supprimé : il faut en refaire un.")
    else: signaler("courrier", [], r, "une boîte mail ne s'ouvre plus")
    return f"{len(trouves)} e-mail(s) administratif(s) sur {len(boites(r))} boîte(s)" + (f" ; erreurs : {len(erreurs)}" if erreurs else "")

def tache_collecte(r, mode):
    """Releve toutes les heures les boites Gmail (sans alerter : le tri est sur la page Collecteur)."""
    import collecteur as C
    tous, err = [], []
    depuis = (date.today() - timedelta(days=2)).strftime("%d-%b-%Y")
    for adresse, code in boites(r):
        try:
            with imaplib.IMAP4_SSL(hote_imap(adresse), timeout=30) as M:
                M.login(adresse, code); M.select("INBOX", readonly=True)
                typ, ids = M.search(None, f"(SINCE {depuis})")
                for i in (ids[0].split() if ids and ids[0] else [])[-300:]:
                    typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID SUBJECT FROM DATE)])")
                    h = email.message_from_bytes(d[0][1])
                    tous.append({"id": h.get("Message-ID", "") or f"{adresse}-{i}", "boite": adresse, "de": dec(h.get("From"))[:120],
                                 "objet": dec(h.get("Subject"))[:200], "date": (h.get("Date") or "")[:31]})
        except Exception as x: err.append(f"{adresse} : {str(x)[:60]}")
    C.ajouter_gmail(tous)
    ecrire(os.path.join(DATA, "collecte-etat.json"), {"boites": len(boites(r)), "en_erreur": len(err), "erreurs": [e.split(" : ")[1] if " : " in e else e for e in err],
                                                      "adresses_en_erreur": [e.split(" : ")[0] for e in err], "quand": datetime.now().strftime("%d/%m %H:%M")})
    signaler("collecte", [f"La boîte {e} ne s'ouvre pas" for e in err], r, "Collecteur : une boîte ne s'ouvre pas",
             "Vérifiez l'adresse et le mot de passe dans les Réglages (case 4). Pour une adresse Infomaniak, l'accès IMAP doit être autorisé.")
    return f"{len(tous)} e-mail(s) relevé(s) sur {len(boites(r))} boîte(s)" + (f" ; erreurs : {'; '.join(err)}" if err else "")

# ---------- Agoda <-> Amenitiz ----------
# 20/12/2026 (Ivo) : tant qu'Agoda n'est pas branche sur Amenitiz, le Coeur lit chaque e-mail de reservation Agoda (boites Gmail)
# et le robot de Pamiers cree la reservation tout seul dans Amenitiz (app/agoda.py). Toutes les 15 minutes.
# Les e-mails Agoda arrives sur GMX (titres seulement) : Ivo est prevenu, a faire a la main.
def tache_agoda(r, mode):
    import agoda as AG
    st = lire(os.path.join(DATA, "agoda.json"), {"vus": []}); vus = set(st.get("vus", [])); nouvelles = []
    res = AG.tache(r, mode, boites(r), envoyer_mail, POUR_IVO, signaler)
    for g in lire(GMX_ATTENTE, []):
        if "agoda" in g["de"].lower() and g["id"] not in vus and re.search(r"r[ée]servation|booking|confirm|annul|cancel|modif", g["objet"].lower()):
            vus.add(g["id"]); nouvelles.append(f"{g['objet'][:120]} ({g['date'][:16]}, boîte {g['boite']})")
    # Preuve du branchement : une reservation dont la source est Agoda arrive dans Amenitiz (liste envoyee par le pont de Pamiers)
    acc = lire(os.path.join(DATA, "restaurant", "arrivees.json"), {})
    branche = True if any("agoda" in (a.get("source") or "").lower() for a in acc.get("presents", []) + acc.get("arrivees", [])) else (st.get("annonce_branche") or None)
    msg = []
    if branche and not st.get("annonce_branche"):
        msg.append("✅ Agoda est maintenant branché sur Amenitiz pour La Rocade : plus de risque de surbooking sur Agoda."); st["annonce_branche"] = True
    if nouvelles and not branche:
        msg.append("⚠️ E-mail(s) Agoda arrivé(s) sur une boîte GMX (le Cœur ne lit que leur titre) : vérifiez qu'elles sont dans Amenitiz, sinon mettez-les à la main.\n" + "\n".join("- " + n for n in nouvelles))
    if msg and st.get("vus") is not None and st.get("init"):
        envoyer_mail(r, POUR_IVO, "Projet 2027 : Agoda", "Bonjour Ivo,\n\n" + "\n\n".join(msg) + "\n\nLe serveur Projet 2027")
    st["init"] = True; st["vus"] = list(vus)[-2000:]; ecrire(os.path.join(DATA, "agoda.json"), st)
    return ("Agoda branché ; " if branche else "Agoda pas encore branché (le Cœur crée les réservations) ; ") + res

# ---------- Codes des chambres (Lock Manager, ordinateur de Pamiers) ----------
# Le pont de Pamiers envoie C:\\CommandeQR\\data\\codes-chambres.json (sans les chiffres des codes).
# Le lundi et le vendredi, si les codes du jour ne sont pas faits a 9 h 50 (robot lance a 9 h depuis le 28/12/2026), Ivo est prevenu tout de suite.
CODES = os.path.join(DATA, "codes-chambres.json")

def recevoir_codes(f):
    # 11/12/2026 : le pont envoie aussi l'etat du ROBOT DES CODES (codes-robot.ps1, ordinateur de La Rocade)
    ancien = lire(CODES, {})
    v = {"recu": datetime.now().strftime("%Y-%m-%d %H:%M"), "fait_le": str(f.get("fait_le", ""))[:20],
         "periode": str(f.get("periode", ""))[:80], "paquets": f.get("paquets_imprimes"),
         "chambres": [{"chambre": str(c.get("chambre", ""))[:6], "etat": str(c.get("etat", ""))[:60]} for c in f.get("chambres", [])[:60] if isinstance(c, dict)]}
    if not f.get("chambres") and ancien.get("chambres"):   # simple nouvelle du robot : on garde les derniers codes connus
        v.update({k: ancien.get(k) for k in ("fait_le", "periode", "paquets", "chambres")})
    v["robot"] = {"etat": str(f.get("robot_etat", ""))[:40], "journal": [str(x)[:160] for x in (f.get("robot_journal") or [])[-8:]],
                  "version": str(f.get("robot_version", ""))[:20], "pont": str(f.get("pont_version", ""))[:20]}
    ecrire(CODES, v)

# ----- Ordres du Coeur au robot des codes -----
# Le pont de La Rocade vient chercher l'ordre (GET /api/pont/codes-ordre) et le donne au robot.
#   ordre ""            -> toutes les chambres du batiment principal (jamais les bungalows)
#   ordre "139 142"     -> seulement ces chambres
#   ordre "ESSAI 161"   -> essai sur un bungalow (161 a 167 : pas de vraie serrure)
# Claude peut aussi deposer un ordre dans le depot : app/ordres/codes-*.json = {"id": "unique", "ordre": "..."}.
CODES_ORDRE = os.path.join(DATA, "codes-ordre.json")
def ordre_codes():
    st = lire(CODES_ORDRE, {"faits": []}); faits = st.get("faits", [])
    if st.get("en_attente") and st["en_attente"]["id"] not in faits: return st["en_attente"]
    try:
        import chambres as C
        for f in sorted(os.listdir(C.ORDRES)):
            if f.startswith("codes") and f.endswith(".json"):
                o = json.load(open(os.path.join(C.ORDRES, f), encoding="utf-8"))
                for x in (o if isinstance(o, list) else [o]):
                    # 28/12/2026 : "le": "AAAA-MM-JJ HH:MM" = ordre donne a partir de cette heure, le jour meme seulement
                    le = str(x.get("le", "")) if isinstance(x, dict) else ""
                    if le and not (le <= datetime.now().strftime("%Y-%m-%d %H:%M") <= le[:10] + " 20:00"): continue
                    if isinstance(x, dict) and x.get("id") and x["id"] not in faits: return {"id": str(x["id"]), "ordre": str(x.get("ordre", ""))[:60]}
    except Exception: pass
    return {}
def ordre_codes_fait(i):
    st = lire(CODES_ORDRE, {"faits": []}); st.setdefault("faits", []).append(str(i)[:60]); st["faits"] = st["faits"][-200:]
    if (st.get("en_attente") or {}).get("id") == i: st["en_attente"] = None   # 28/12/2026 : None faisait planter, l'ordre revenait sans fin
    ecrire(CODES_ORDRE, st)
def donner_ordre_codes(ordre=""):
    st = lire(CODES_ORDRE, {"faits": []}); i = datetime.now().strftime("coeur-%Y%m%d-%H%M")
    st["en_attente"] = {"id": i, "ordre": ordre}; ecrire(CODES_ORDRE, st); return i

def tache_codes(r, mode):
    c = lire(CODES, {}); auj = date.today().isoformat()
    rob = c.get("robot") or {}; re_ = rob.get("etat", "")
    pb, faits = [], []
    if not str(c.get("fait_le", "")).startswith(auj) and re_.startswith(auj) and "ENCOURS" in re_:
        try: dure = (datetime.now() - datetime.strptime(re_[:16], "%Y-%m-%d %H:%M")).total_seconds() / 60
        except Exception: dure = 0
        if dure < 75: return f"⏳ Le robot des codes travaille (commencé à {re_[11:16]}), on attend"
    if not str(c.get("fait_le", "")).startswith(auj):
        pb.append(f"Les codes des chambres d'aujourd'hui ne sont pas encore faits (derniers codes : {c.get('fait_le') or 'inconnu'}).")
        # Le Coeur repare tout seul : s'il n'est pas en train de tourner, il relance le robot des codes
        if not (re_.startswith(auj) and "ENCOURS" in re_):
            donner_ordre_codes(""); faits.append("robot des codes relancé par le serveur")
        if rob.get("journal"): pb.append("Dernières nouvelles du robot : " + " | ".join(rob["journal"][-3:]))
    else:
        rates = [x["chambre"] for x in c.get("chambres", []) if "fait" not in x.get("etat", "") and "long" not in x.get("etat", "")]
        if rates: pb.append("Codes pas faits pour les chambres : " + ", ".join(rates))
    signaler("codes", pb, r, "codes des chambres de La Rocade",
             "Le serveur a relancé le robot des codes tout seul. Si ça ne passe toujours pas : vérifier que l'ordinateur de La Rocade est allumé, "
             "écran non verrouillé, Lock Manager ouvert. Sinon, faire les codes à la main dans Lock Manager (Temporary Guest Code), sans agrandir la fenêtre.")
    return ("⚠️ " + " ; ".join(pb) if pb else f"✅ Codes faits le {c.get('fait_le')} ({len(c.get('chambres', []))} chambres)") + (" (" + " ; ".join(faits) + ")" if faits else "")

def tache_robot_codes(r, mode):
    """Tous les jours : le Coeur verifie que le robot des codes de La Rocade est pret (ordinateur allume, pont et robot installes)."""
    c = lire(CODES, {}); rob = c.get("robot") or {}; pb = []
    try: age = (datetime.now() - datetime.strptime(c.get("recu", ""), "%Y-%m-%d %H:%M")).total_seconds() / 3600
    except Exception: age = 999
    if age > 3: pb.append(f"L'ordinateur de La Rocade ne donne plus de nouvelles du robot des codes depuis {int(age) if age < 999 else '?'} h (ordinateur éteint, ou programme du pont arrêté).")
    elif not rob.get("version"): pb.append("Le robot des codes n'est plus installé sur l'ordinateur de La Rocade (fichier codes-robot.ps1 absent).")
    e = rob.get("etat", "")
    if "ECHEC 3" in e: pb.append(f"Le dernier passage du robot des codes a échoué 3 fois ({e[:16]}).")
    signaler("robotcodes", pb, r, "robot des codes des chambres (La Rocade)",
             "Que faire : allumer l'ordinateur de La Rocade (écran non verrouillé), laisser Lock Manager ouvert. Le robot et le serveur s'occupent du reste.")
    return "⚠️ " + " ; ".join(pb) if pb else f"✅ Robot des codes prêt (version {rob.get('version')}, dernier passage : {e or 'aucun'})"

# ---------- Coffre des codes : controle toutes les heures ----------
def tache_cles(r, mode):
    """Teste les codes VosFactures et Gmail. S'il ne marche plus, remet tout seul un ancien code du coffre qui marche ;
    sinon previent Ivo une seule fois, avec quoi faire."""
    import app as A
    pb, faits = [], []
    for k, nom, test, aide in (
        ("vf_cle", "VosFactures", lambda v: A.test_vf(v, r["vf_domaine"]),
         "VosFactures → Paramètres → Intégration → « Ajouter un nouveau code », puis le coller sur la page Réglages du serveur (case 1)."),
        ("gmail_code", "Gmail", lambda v: A.test_gmail(r["gmail_adresse"], v),
         "Créer un nouveau mot de passe d'application Google pour " + r.get("gmail_adresse", "") + ", puis le coller sur la page Réglages du serveur."),
    ):
        v = r.get(k)
        if not v: continue
        if test(v): A.coffre_garder(k, v); continue
        bon = next((x["v"] for x in reversed(A.lire(A.COFFRE, {}).get(k, [])) if x.get("v") != v and test(x["v"])), None)
        if bon:
            rr = A.lire(A.REGLAGES, {}); rr[k] = bon; A.ecrire(A.REGLAGES, rr); faits.append(f"{nom} : ancien code remis tout seul")
        else:
            pb.append(f"Le code {nom} du serveur est refusé (désactivé ou supprimé chez {nom}). Que faire : {aide}")
    # Cle de la sauvegarde chiffree : envoyee une seule fois a Ivo, puis effacee du serveur (elle reste dans le coffre root)
    ck = os.path.join(DATA, "cle-sauvegarde-a-envoyer.txt")
    if os.path.exists(ck):
        try:
            envoyer_mail(r, POUR_IVO, "🔑 Projet 2027 : clé de la sauvegarde — À GARDER, ne pas effacer",
                         "Bonjour Ivo,\n\nChaque nuit, le serveur fait une copie chiffrée de toutes ses données. Elle arrive toute seule sur vos ordinateurs, dans « Partage hotels » → « _sauvegarde-serveur ».\n\n"
                         "Si un jour le serveur était perdu, cette clé permet de tout remettre :\n\n" + open(ck).read().strip() +
                         "\n\nGardez cet e-mail (ne l'effacez pas). Ne le transférez à personne.\n\nLe serveur Projet 2027")
            os.remove(ck); faits.append("clé de sauvegarde envoyée à Ivo")
        except Exception: pass
    try: signaler("cles", pb, r, "un code ne marche plus", "Tant que ce n'est pas fait, les tâches qui en ont besoin ne peuvent pas tourner.")
    except Exception: pass  # si c'est Gmail qui est en panne, l'alerte reste affichee sur la page du serveur
    if pb: raise RuntimeError(" ; ".join(pb))
    return "✅ Codes VosFactures et Gmail OK" + (" (" + " ; ".join(faits) + ")" if faits else "")

FONCTIONS = {"cles": tache_cles, "menu": tache_menu, "alertes": tache_alertes, "pec": tache_pec, "secretaire": tache_secretaire, "prepa115": tache_prevision("115"), "prepacd": tache_prevision("CD"),
             "envoi115": tache_envoi115, "envoicd": tache_envoi_essai("Département"), "veille": tache_veille, "soiree": tache_soiree, "courrier": tache_courrier, "agoda": tache_agoda, "collecte": tache_collecte, "codes": tache_codes, "robotcodes": tache_robot_codes, "relances": lambda r, mode: __import__("relances").tache(r, mode),
             "prospection": lambda r, mode: __import__("prospection").tache(r, mode, envoyer_mail, POUR_IVO),
             "gmx": lambda r, mode: __import__("gmx").tache(r, mode, envoyer_mail, POUR_IVO, signaler),
             "impressions": lambda r, mode: __import__("impressions").tache(r, mode, envoyer_mail, POUR_IVO, signaler)}

def tache_telsms(r, mode):
    """Controle du telephone SMS de l'hotel : cle httpSMS valable, telephone inscrit, signe de vie recent, derniers SMS pas en echec."""
    import app as A, urllib.request, urllib.parse
    if not r.get("httpsms_cle"): return "httpSMS pas encore relié (rien à contrôler)"
    pb = []
    try:
        tels = A.etat_telephone_httpsms(r)
        de = A.numero_fr(r.get("httpsms_de") or "")
        if not any(t.get("phone_number") == de for t in tels): pb.append("le téléphone de l'hôtel n'est plus inscrit dans httpSMS (application déconnectée ?)")
        elif not any(t.get("phone_number") == de and t.get("fcm_token") for t in tels): pb.append("l'application httpSMS du téléphone n'est plus reliée")
        try:
            q = urllib.parse.urlencode({"owner": de, "limit": 1, "skip": 0})
            req = urllib.request.Request("https://api.httpsms.com/v1/heartbeats?" + q, headers={"Accept": "application/json", "x-api-key": A.sms_nettoyer(r["httpsms_cle"]), "User-Agent": "Mozilla/5.0 (Projet2027; La Rocade)"})
            with urllib.request.urlopen(req, timeout=30) as h: hb = json.load(h).get("data") or []
            if hb:
                quand = datetime.fromisoformat(str(hb[0].get("timestamp") or hb[0].get("created_at")).replace("Z", "+00:00"))
                ecart = (datetime.now(quand.tzinfo) - quand).total_seconds() / 60
                if ecart > 180: pb.append(f"le téléphone de l'hôtel ne donne plus signe de vie depuis {int(ecart)} min (éteint, plus de batterie ou plus d'internet ?)")
        except Exception: pass
        for m in A.etat_httpsms(r, n=3):
            if str(m.get("status")) == "failed" and str(m.get("created_at", ""))[:10] == datetime.utcnow().strftime("%Y-%m-%d"):
                pb.append("un SMS d'essai n'est pas parti : " + str(m.get("failure_reason") or "")[:150]); break
    except Exception as x:
        pb.append(f"httpSMS ne répond pas ou refuse la clé : {str(x)[:150]}")
    signaler("telsms", pb, r, "le téléphone SMS de l'hôtel a un problème",
             "Vérifiez que le téléphone de l'hôtel est branché, allumé, avec le Wi-Fi, et que l'application httpSMS est ouverte. En attendant, les clients reçoivent leur code par e-mail.")
    return "⚠️ " + " ; ".join(pb) if pb else "✅ Téléphone SMS relié"

FONCTIONS["telsms"] = tache_telsms
FONCTIONS["resaivo"] = lambda r, mode: __import__("resa_ivo").tache(r, mode, envoyer_mail, POUR_IVO)
FONCTIONS["factures"] = lambda r, mode: __import__("controle_factures").tache(r, mode, envoyer_mail, POUR_IVO)
FONCTIONS["smsclients"] = lambda r, mode: __import__("sms_auto").tache(r, mode, envoyer_mail, POUR_IVO, signaler)

def lancer(cle, r):
    e = etat(); t = e.setdefault(cle, {}); mode = MODES_FORCES.get(cle) or t.get("mode") or next(x[4] for x in TACHES if x[0] == cle)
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
