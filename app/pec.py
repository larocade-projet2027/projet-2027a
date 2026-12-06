# Projet 2027 - Controle des prises en charge du 115 (SIAO 09 / Herisson Bellor) et du Conseil Departemental.
# Remplace le controle quotidien fait par Claude :
#  - lit les e-mails du 115 et du Departement (boite comptabilite.larocade, lecture seule) et leurs PDF ;
#  - compare avec les clients presents a La Rocade (page d'accueil de Pamiers, envoyee par le pont) ;
#  - liste ce qu'il faut corriger dans Amenitiz et previent Ivo une seule fois par probleme.
# Regles d'Ivo :
#  - 115 (24/11/2026) : tout client du 115 present est prolonge jusqu'a la fin du mois ; on n'arrete que sur un e-mail d'ARRET.
#    Si son depart Amenitiz arrive dans les 3 jours (ou est passe) sans arret : reculer le depart au 1er du mois suivant
#    (au 1er du mois d'apres si on est le 26 ou apres).
#  - Departement : le depart Amenitiz doit correspondre a la fin de prise en charge annoncee.
import email, email.header, email.utils, imaplib, io, json, os, re, sys, time, unicodedata
from datetime import date, datetime, timedelta
from html import unescape

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
DATA = "/data/pec"
EXPEDITEURS = {"115": ["herissonbellor.fr", "siao115", "dk.hb@wanadoo.fr", "sr.hb@orange.fr"], "CD": ["ariege.fr"]}
JOURS_LECTURE = 120  # premier passage : e-mails des 4 derniers mois

def chemin(*p): return os.path.join(DATA, *p)
def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d
def ecrire(f, v):
    os.makedirs(os.path.dirname(f), exist_ok=True); t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)

def norm(t): return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")
def mots(t): return {m for m in re.findall(r"[a-z]{3,}", norm(t)) if m not in VIDES}
VIDES = {"mme", "madame", "monsieur", "epouse", "facture", "sandra", "conseil", "departemental", "departement", "pension", "complete", "chambre",
         "pdj", "les", "des", "avec", "sans", "enfant", "enfants", "ados", "ans", "demi", "low", "cost", "double", "simple", "personne", "personnes",
         "special", "ancien", "ansien", "pansion", "complet", "anfant", "bebe", "arive", "mesiur", "tout", "sol", "jour", "travaj", "repa", "email",
         "consej", "connsej", "departmantal", "attribuee", "auto", "prise", "charge", "reservation", "hotel", "rocade"}
def jour(t):
    try: return datetime.strptime(t.strip()[:10], "%d/%m/%Y").date()
    except Exception: return None
def fr(d): return d.strftime("%d/%m/%Y") if d else "?"

# ---------------- Lecture des e-mails ----------------
def dec(v):
    out = ""
    for t, enc in email.header.decode_header(v or ""):
        out += t.decode(enc or "utf-8", "replace") if isinstance(t, bytes) else t
    return out

def texte_pdf(b):
    try:
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(b)).pages[:4])
    except Exception as x:
        return f"[PDF illisible : {x}]"

def corps(msg):
    plain, html_, pdfs = "", "", []
    for part in msg.walk():
        ct = part.get_content_type(); nom = dec(part.get_filename() or "")
        if nom.lower().endswith(".pdf") or ct == "application/pdf":
            pdfs.append({"nom": nom, "texte": texte_pdf(part.get_payload(decode=True) or b"")})
        elif ct in ("text/plain", "text/html") and not part.get_filename():
            t = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
            if ct == "text/plain" and not plain: plain = t
            elif ct == "text/html" and not html_: html_ = unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>", " ", t)))
    txt = plain or html_
    # on coupe l'historique cite (ancien message) pour ne lire que le nouveau texte
    txt = re.split(r"\n\s*(?:Le .{5,80} a écrit|De ?: |From: |-----)", txt)[0]
    return re.sub(r"[ \t\r]+", " ", txt).strip()[:4000], pdfs

def lire_pdf_115(t):
    """Fiche « Le 115 oriente a l'etablissement » : dates, personnes, observations."""
    f = {}
    m = re.search(r"Du\s+(\d\d/\d\d/\d{4})\s+Au\s+(\d\d/\d\d/\d{4})", t)
    if m: f["du"], f["au"] = m.group(1), m.group(2)
    bloc = re.split(r"Nom\s+Pr[ée]nom\s+Adulte\s+Enfant\s+Age", t)
    personnes = []
    if len(bloc) > 1:
        for l in re.split(r"Restauration", bloc[1])[0].splitlines():
            l = l.strip()
            m = re.match(r"([A-ZÀ-Ü][A-ZÀ-Ü' -]+?)\s+([A-Za-zÀ-ÿ' -]+?)\s+(X|\d)\s*(X|\d)?\s+([\d.,]+)\s*$", l)
            if m: personnes.append({"nom": m.group(1).strip(), "prenom": m.group(2).strip().title(), "age": m.group(5)})
    f["personnes"] = personnes
    o = re.search(r"Observations\s*:\s*(.*?)(?:Au-del|$)", t, re.S)
    f["observations"] = re.sub(r"\s+", " ", o.group(1)).strip()[:300] if o else ""
    f["annule_remplace"] = "ANNULE ET REMPLACE" in t.upper()
    return f

MOTS_ARRET = r"\barr[eê]t\b|fin de (?:la )?prise en charge|fin de pec|exclu|annul(?!e et rempla)|ne sera pas (?:prolong|renouvel)|pas de prolongation|quitt|d[ée]part\b|sortie"
MOTS_FACTURE = r"factur.{0,80}(?:trouve pas|manque|envoyer|renvoyer|pas re[cç]u|merci de)|(?:trouve pas|pas re[cç]u|manque).{0,60}factur"

def scanner(r):
    """Lit les nouveaux e-mails du 115 et du Departement et les range dans emails.json."""
    import imaplib
    connus = lire(chemin("emails.json"), [])
    ids = {e["id"] for e in connus}
    depuis = (date.today() - timedelta(days=JOURS_LECTURE if not connus else 10)).strftime("%d-%b-%Y")
    nouveaux = []
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=60) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")
        M.select(tous, readonly=True)
        for org, liste in EXPEDITEURS.items():
            for qui in liste:
                typ, res = M.search(None, f'(SINCE {depuis} FROM "{qui}")')
                for i in (res[0].split() if res and res[0] else []):
                    typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
                    mid = email.message_from_bytes(d[0][1]).get("Message-ID", "").strip() or f"{qui}-{i.decode()}"
                    if mid in ids: continue
                    typ, d = M.fetch(i, "(BODY.PEEK[])")
                    msg = email.message_from_bytes(d[0][1])
                    try: quand = email.utils.parsedate_to_datetime(msg.get("Date")).astimezone().strftime("%Y-%m-%d %H:%M")
                    except Exception: quand = date.today().isoformat() + " 00:00"
                    txt, pdfs = corps(msg)
                    e = {"id": mid, "organisme": org, "quand": quand, "objet": dec(msg.get("Subject")), "de": dec(msg.get("From")), "texte": txt,
                         "fiches": [dict(lire_pdf_115(p["texte"]), fichier=p["nom"]) for p in pdfs if org == "115"],
                         "pdf_texte": [p["texte"][:3000] for p in pdfs if org == "CD"]}
                    sujet = norm(e["objet"] + " " + txt)
                    e["arret"] = bool(re.search(MOTS_ARRET, sujet))
                    e["reclame_facture"] = bool(re.search(MOTS_FACTURE, sujet))
                    e["dates"] = re.findall(r"(\d\d/\d\d/\d{4})", e["objet"] + " " + txt + " " + " ".join(e["pdf_texte"]))[:10]
                    ids.add(mid); nouveaux.append(e)
    tout = sorted(connus + nouveaux, key=lambda e: e["quand"])[-1500:]
    ecrire(chemin("emails.json"), tout)
    return nouveaux

# ---------------- Clients presents (page d'accueil de Pamiers) ----------------
def organisme_client(a):
    t = norm(" ".join(a.get(k, "") for k in ("nom", "entreprise", "commentaire")))
    if re.search(r"conseil|consej|connsej|depart[ea]?m[ae]n?t|\bcd\b|\bdsd\b", t): return "CD"
    if re.search(r"\b115\b|sandra|siao|herisson", t): return "115"
    return None

def clients():
    d = lire("/data/restaurant/arrivees.json", {})
    out = []
    for a in d.get("presents", []) or d.get("arrivees", []):
        org = organisme_client(a)
        if not org: continue
        c = dict(a); c["organisme"] = org
        m = re.match(r"\s*(1\d\d)\b", a.get("commentaire", "")) or re.search(r"\b(1\d\d)\b", a.get("commentaire", ""))
        c["chambre"] = m.group(1) if m else ""
        c["mots"] = sorted(mots(a.get("nom", "") + " " + a.get("entreprise", "") + " " + a.get("commentaire", "")) - {"ok"})
        out.append(c)
    return out, d.get("recu")

def concerne(e, c):
    """Cet e-mail parle-t-il de ce client ? (nom de famille present des deux cotes)"""
    if e["organisme"] != c["organisme"]: return False
    noms = set()
    for f in e.get("fiches", []):
        for p in f.get("personnes", []): noms |= mots(p["nom"])
    if not noms: noms = mots(e["objet"] + " " + e["texte"][:1500] + " " + " ".join(e.get("pdf_texte", []))[:1500])
    return bool(noms & set(c["mots"]))

def premier_du_mois_suivant(d):
    m = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return (m.replace(day=28) + timedelta(days=4)).replace(day=1) if d.day >= 26 else m

# ---------------- Controle ----------------
def controler(r, lire_mails=True):
    premier = not lire(chemin("emails.json"), [])
    nouveaux = scanner(r) if lire_mails else []
    if premier: nouveaux = []  # premier passage : on ne renvoie pas 4 mois d'e-mails a Ivo
    mails = lire(chemin("emails.json"), [])
    presents, recu = clients()
    auj = date.today()
    actions, problemes, fiches = [], [], []
    if not recu or time.time() - recu > 6 * 3600:
        problemes.append({"cle": "pamiers", "texte": "Pas de nouvelles de la page d'accueil de Pamiers depuis plus de 6 heures : clients présents inconnus (ordinateur de Pamiers éteint ?)."})
    for c in presents:
        les_mails = [e for e in mails if concerne(e, c)]
        pec = [(e, f) for e in les_mails for f in e.get("fiches", []) if f.get("au")]
        derniere = max(pec, key=lambda x: (jour(x[1]["au"]) or date.min, x[0]["quand"]), default=None)
        arret = next((e for e in sorted(les_mails, key=lambda e: e["quand"], reverse=True) if e["arret"]), None)
        if arret and derniere and arret["quand"] < derniere[0]["quand"]: arret = None  # une nouvelle prise en charge apres l'arret
        depart = jour(c.get("depart", "")); qui = (c.get("entreprise") or c.get("nom") or "?").replace("115 //", "").strip()
        lien = f"https://hotel-la-rocade.amenitiz.io/fr/admin/reservations?search%5Bsearch_term%5D={c.get('id', '')}"
        fin_pec = None
        if c["organisme"] == "CD":
            dates = [jour(x) for e in les_mails for x in e.get("dates", [])]
            dates = [d for d in dates if d and d >= auj - timedelta(days=60)]
            fin_pec = max(dates) if dates else None
        elif derniere: fin_pec = jour(derniere[1]["au"])
        fiche = {"id": c.get("id"), "organisme": c["organisme"], "qui": qui, "chambre": c["chambre"], "arrivee": c.get("arrivee"), "depart": c.get("depart"),
                 "fin_pec": fr(fin_pec) if fin_pec else "", "dernier_mail": les_mails[-1]["quand"][:10] if les_mails else "", "nb_mails": len(les_mails),
                 "arret": f"{arret['quand'][:10]} : {arret['objet'][:80]}" if arret else "", "lien": lien}
        fiches.append(fiche)
        if not c.get("commentaire", "").strip():
            problemes.append({"cle": f"vide-{c.get('id')}", "texte": f"{qui} : commentaire vide dans Amenitiz / page d'accueil."})
        if not les_mails and (jour(c.get("arrivee", "")) or date.min) >= auj - timedelta(days=30):
            problemes.append({"cle": f"sansmail-{c.get('id')}", "texte": f"{qui} (chambre {c['chambre'] or '?'}, {c['organisme']}) est à l'hôtel, mais arrivé·e depuis moins d'un mois, mais aucun e-mail de prise en charge trouvé."})
        if not depart: continue
        if c["organisme"] == "115":
            if arret:
                d_arret = max([jour(x) for x in arret.get("dates", []) if jour(x)] or [None], key=lambda d: d or date.min)
                fiche["statut"] = "arrêt reçu"
                problemes.append({"cle": f"arret-{arret['id']}", "texte": f"⛔ 115 : e-mail d'ARRÊT pour {qui} (chambre {c['chambre']}) le {arret['quand'][:10]} : « {arret['objet'][:90]} ». Mettre le départ au lendemain de la dernière nuit prise en charge" + (f" (date dans l'e-mail : {fr(d_arret)})" if d_arret else "") + "."})
            elif (depart - auj).days <= 3:
                cible = premier_du_mois_suivant(auj)
                if depart < cible:
                    actions.append({"cle": f"recul-{c.get('id')}-{cible}", "id": c.get("id"), "qui": qui, "chambre": c["chambre"], "avant": fr(depart), "apres": fr(cible), "lien": lien,
                                    "pourquoi": "115 sans e-mail d'arrêt : prolongé jusqu'à la fin du mois (règle du 24/11)"})
        elif c["organisme"] == "CD" and fin_pec and fin_pec >= auj and not (fin_pec <= depart <= fin_pec + timedelta(days=1)):
            problemes.append({"cle": f"cd-{c.get('id')}-{fin_pec}-{depart}", "texte": f"Département : pour {qui} (chambre {c['chambre']}), la dernière date lue dans les e-mails est le {fr(fin_pec)}, mais le départ dans Amenitiz est le {fr(depart)}. À vérifier (fin de prise en charge ou prolongation ?)."})
    # Prises en charge recues pour quelqu'un qui n'est pas a l'hotel
    for e in mails:
        if e["quand"][:10] < (auj - timedelta(days=7)).isoformat(): continue
        for f in e.get("fiches", []):
            du = jour(f.get("du", ""))
            if not du or du > auj or not f.get("personnes"): continue
            n = mots(f["personnes"][0]["nom"])
            if not any(n & set(c["mots"]) for c in presents if c["organisme"] == "115"):
                problemes.append({"cle": f"absent-{e['id']}-{f['personnes'][0]['nom']}", "texte": f"115 : prise en charge reçue pour {f['personnes'][0]['nom']} {f['personnes'][0]['prenom']} (du {f.get('du')} au {f.get('au')}), mais introuvable parmi les clients présents (pas arrivé·e, ou nom différent dans Amenitiz ?)."})
        if e["reclame_facture"]:
            problemes.append({"cle": f"facture-{e['id']}", "texte": f"🧾 {e['organisme']} réclame une facture ({e['quand'][:10]}) : « {e['objet'][:90]} ». Il faut la faire et l'envoyer."})
    faits = set(lire(chemin("faits.json"), []))
    actions = [a for a in actions if a["cle"] not in faits]
    etat = {"controle": datetime.now().strftime("%d/%m/%Y %H:%M"), "actions": actions, "robot_fait": lire(chemin("etat.json"), {}).get("robot_fait", [])[-30:], "problemes": problemes, "fiches": sorted(fiches, key=lambda f: (f["organisme"], f["chambre"])),
            "nouveaux_mails": [{"quand": e["quand"], "organisme": e["organisme"], "objet": e["objet"]} for e in nouveaux]}
    ecrire(chemin("etat.json"), etat)
    return etat

def prevenir(r, etat, envoyer_mail, pour):
    """Un e-mail a Ivo seulement pour ce qui est nouveau (jamais deux fois la meme chose)."""
    deja = set(lire(chemin("deja_signale.json"), []))
    neuf_a = [a for a in etat["actions"] if a["cle"] not in deja]
    neuf_p = [p for p in etat["problemes"] if p["cle"] not in deja]
    lignes = []
    if etat["nouveaux_mails"]:
        lignes.append("📩 Nouveaux e-mails :")
        lignes += [f"- {m['organisme']} — {m['objet']} ({m['quand'][8:10]}/{m['quand'][5:7]} {m['quand'][11:]})" for m in etat["nouveaux_mails"]]
    if neuf_a:
        lignes.append("\n🔄 Dates de départ à changer dans Amenitiz (le robot de Pamiers le fait tout seul dans les minutes qui viennent) :")
        lignes += [f"- {a['qui']} (chambre {a['chambre']}) : départ du {a['avant']} → {a['apres']} — {a['pourquoi']}" for a in neuf_a]
    if neuf_p:
        lignes.append("\n⚠️ À regarder :")
        lignes += ["- " + p["texte"] for p in neuf_p]
    if not (neuf_a or neuf_p): return "rien de nouveau"
    envoyer_mail(r, pour, f"Projet 2027 : 115 / Département — {len(neuf_a)} date(s) à changer, {len(neuf_p)} point(s) à regarder",
                 "Bonjour Ivo,\n\n" + "\n".join(lignes) + "\n\nTout le détail, avec un bouton « Fait » pour chaque changement :\nhttps://200-234-73-222.sslip.io/pec\n\nLe serveur Projet 2027")
    ecrire(chemin("deja_signale.json"), list(deja | {a["cle"] for a in neuf_a} | {p["cle"] for p in neuf_p})[-3000:])
    return f"{len(neuf_a)} date(s) à changer, {len(neuf_p)} point(s) signalés à Ivo"
