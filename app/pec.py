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
EXPEDITEURS = {"115": ["herissonbellor.fr", "siao115", "dk.hb@wanadoo.fr", "sr.hb@orange.fr"], "CD": ["ariege.fr"], "PREF": ["ariege.gouv.fr"]}
JOURS_LECTURE = 120  # premier passage : e-mails des 4 derniers mois

PROLONGES = date(2027, 5, 1)  # Ivo, 30/12/2026 : tous les 115 / Departement presents sont bloques jusqu'a cette date (pas d'alerte « a verifier »)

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
        import cases
        try: cc = cases.lire_cases(b)
        except Exception as x: cc = {"choix": "", "diag": f"erreur {x}"}
        rd = PdfReader(io.BytesIO(b))
        t = "\n".join((p.extract_text() or "") for p in rd.pages[:4])
        # Cases cochees de la fiche (repas pris en charge...) : champs de formulaire du PDF
        try:
            ch = []
            for k, v in (rd.get_fields() or {}).items():
                val = v.get("/V") if isinstance(v, dict) else None
                if val not in (None, "", "/Off", "Off"): ch.append(f"{k}={val}")
            if ch: t += "\n[CHAMPS] " + " ; ".join(ch)
        except Exception: pass
        # Case cochee du bloc Restauration (croix dessinee) : lue par cases.py (regle d'Ivo 12/12/2026)
        if "Restauration" in t: t += f"\n[COCHE] {cc['choix']} | {cc['diag'][:200]}"
        return t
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

def dates_barres(t):
    """30/12/2026 : le 115 ecrit parfois « 30-12-2026 » ou « 30.12.2026 » -> toujours « 30/12/2026 » (avant : fiche sautee sans rien dire)."""
    return re.sub(r"(?<!\d)(\d{1,2})\s?([/.\-\u2010-\u2013])\s?(\d{1,2})\s?\2\s?(20\d\d)(?!\d)", lambda m: f"{int(m[1]):02d}/{int(m[3]):02d}/{m[4]}", t or "")

def lire_pdf_115(t):
    """Fiche « Le 115 oriente a l'etablissement » : dates, personnes, observations."""
    f = {}; t = dates_barres(t)
    m = re.search(r"Du\s+(\d\d/\d\d/\d{4})\s+Au\s+(\d\d/\d\d/\d{4})", t)
    if m: f["du"], f["au"] = m.group(1), m.group(2)
    else:
        # 10/12/2026 : « Du 10/12/2026 Au Jusqu'a nouvel ordre » -> pas de date de fin (regle du 24/11 : jusqu'au 1er du mois suivant)
        m = re.search(r"Du\s+(\d\d/\d\d/\d{4})", t)
        if m: f["du"] = m.group(1)
        if re.search(r"nouvel\s+ordre", t, re.I): f["nouvel_ordre"] = True
    bloc = re.split(r"Nom\s+Pr[ée]nom\s+Adulte\s+Enfant\s+Age", t)
    personnes = []
    if len(bloc) > 1:
        for l in re.split(r"Restauration", bloc[1])[0].splitlines():
            l = l.strip()
            m = re.match(r"([A-ZÀ-Ü][A-ZÀ-Ü' -]*[A-ZÀ-Ü])\s+([A-Za-zÀ-ÿ' -]+?)\s+(X|\d)\s*(X|\d)?\s+([\d.,]+)\s*$", l)
            if m: personnes.append({"nom": m.group(1).strip(), "prenom": m.group(2).strip().title(), "age": m.group(5)})
    f["personnes"] = personnes
    # Repas pris en charge (bloc « Restauration » de la fiche) : petit dejeuner / dejeuner / diner (regle d'Ivo 12/12/2026 :
    # la facture suit la prise en charge du 115, pas l'ancienne facture)
    ck = re.search(r"\[COCHE\] *([a-z_]*) *\| *(.*)$", t)
    f["repas_coche"], f["coche_diag"] = (ck.group(1), ck.group(2).strip()) if ck else ("", "")
    t = t.split("[COCHE]")[0]
    cm = re.search(r"\[CHAMPS\](.*)$", t, re.S); f["champs"] = re.sub(r"\s+", " ", cm.group(1)).strip()[:400] if cm else ""
    t = t.split("[CHAMPS]")[0]
    rs = re.search(r"Restauration(.*?)(?:Observations|Au-del|$)", t, re.S)
    f["restauration"] = re.sub(r"\s+", " ", rs.group(1)).strip()[:400] if rs else ""
    o = re.search(r"Observations\s*:\s*(.*?)(?:Au-del|$)", t, re.S)
    f["observations"] = re.sub(r"\s+", " ", o.group(1)).strip()[:300] if o else ""
    f["annule_remplace"] = "ANNULE ET REMPLACE" in t.upper()
    return f

MOTS_ARRET = r"\best annulee?\b|\barr[eê]t\b|fin de (?:la )?prise en charge|fin de pec|exclu|annul(?!e et rempla)|ne sera pas (?:prolong|renouvel)|pas de prolongation|quitt|d[ée]part\b|sortie"
MOTS_FACTURE = r"factur.{0,80}(?:trouve pas|manque|envoyer|renvoyer|pas re[cç]u|merci de)|(?:trouve pas|pas re[cç]u|manque).{0,60}factur"

def scanner(r):
    """Lit les nouveaux e-mails du 115 et du Departement et les range dans emails.json."""
    import imaplib
    connus = lire(chemin("emails.json"), [])
    ids = {e["id"] for e in connus}
    jours = 10
    try: jours = max(10, int(open(chemin("relire-jours")).read().strip()))
    except Exception: pass
    depuis = (date.today() - timedelta(days=JOURS_LECTURE if not connus else jours)).strftime("%d-%b-%Y")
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
                         "pdf_texte": [p["texte"][:3000] for p in pdfs]}
                    sujet = norm(e["objet"] + " " + txt)
                    e["arret"] = bool(re.search(MOTS_ARRET, sujet))
                    e["reclame_facture"] = bool(re.search(MOTS_FACTURE, sujet))
                    e["dates"] = re.findall(r"(\d\d/\d\d/\d{4})", dates_barres(e["objet"] + " " + txt + " " + " ".join(e["pdf_texte"])))[:10]
                    ids.add(mid); nouveaux.append(e)
    tout = sorted(connus + nouveaux, key=lambda e: e["quand"])[-1500:]
    ecrire(chemin("emails.json"), tout)
    try: os.remove(chemin("relire-jours"))
    except Exception: pass
    # e-mails anciens relus (relecture des fiches) : gardes, mais pas signales comme nouveaux
    lim = (date.today() - timedelta(days=10)).isoformat()
    return [e for e in nouveaux if e["quand"] >= lim]

# ---------------- Clients presents (page d'accueil de Pamiers) ----------------
GENERIQUES = {"ok", "est", "les", "des", "une", "pour", "avec", "attribuee", "auto", "donnee", "planning", "amenitiz", "non", "smoking", "ancien", "ansien",
              "pansion", "complet", "comlet", "facture", "repas", "seulement", "depuis", "plus", "enfant", "anfant", "bebe", "societe", "soiree", "etape"}

def organisme_client(a):
    t = norm(" ".join(a.get(k, "") for k in ("nom", "entreprise", "commentaire")))
    t = re.sub(r"(?:est|donnee?|gardee?s?|reservee?s?|libre)s?\s+(?:au|pour le)\s+115", " ", t)  # « la 155 est au 115 » ne fait pas un client 115
    if re.search(r"conseil|consej|connsej|depart[ea]?m[ae]n?t|\bcd\b|\bdsd\b", t): return "CD"
    if re.search(r"\b115\b|sandra|siao|herisson", t): return "115"
    if re.search(r"pr[ea]fect", t): return "PREF"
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
        nm = mots(a.get("nom", "") + " " + a.get("entreprise", "")) - GENERIQUES
        c["mots"] = sorted(nm or (mots(a.get("commentaire", "")) - GENERIQUES))
        out.append(c)
    return out, d.get("recu")

def concerne(e, c):
    """Cet e-mail parle-t-il de ce client ? (nom de famille present des deux cotes)"""
    if e["organisme"] != c["organisme"]: return False
    noms = set()
    for f in e.get("fiches", []):
        for p in f.get("personnes", []): noms |= mots(p["nom"])
    if not noms: noms = noms_du_texte(e)
    return bool(noms & set(c["mots"]))

def noms_du_texte(e):
    t = e["objet"] + " " + e["texte"][:2500] + " " + " ".join(e.get("pdf_texte", []))[:1500]
    n = {w for w in re.findall(r"\b[A-ZÀ-Ü][A-ZÀ-Ü'\-]{2,}\b", t)}
    n |= {m for m in re.findall(r"\b(?:Mme|Madame|Mr|M\.|Monsieur|Mlle)\s+([A-ZÀ-Ü][A-Za-zÀ-ÿ'\-]{2,})", t)}
    return set().union(*[mots(x) for x in n]) - VIDES - GENERIQUES - {"siao", "urgence", "rocade", "hotel", "fwd", "urgent", "pdf", "resa", "dsd", "daefp", "ase", "cordialement", "bonjour"} if n else set()

def annulations(mails):
    """Noms dont la prise en charge a ete annulee par e-mail (« la reservation pour Mr X est annulee »), avec la date de l'e-mail."""
    out = {}
    for e in mails:
        t = norm(e["objet"] + " " + e["texte"][:1500])
        if re.search(r"\best annulee?s?\b|\bannulation\b|\bsont annulees\b|reservation annulee", t):
            for n in noms_du_texte(e): out[n] = max(out.get(n, ""), e["quand"])
    return out

def fin_nouvel_ordre(d):
    """« Jusqu'a nouvel ordre » = client stable (Ivo, 30/12/2026) : reservation longue, 3 mois apres le 1er du mois suivant (30/12 -> 01/05)."""
    m = premier_du_mois_suivant(d) if d.day >= 26 else (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    k = m.month - 1 + 3
    return date(m.year + k // 12, k % 12 + 1, 1)

def premier_du_mois_suivant(d):
    m = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return (m.replace(day=28) + timedelta(days=4)).replace(day=1) if d.day >= 26 else m


# ---------------- Creation automatique dans Amenitiz (regles d'Ivo du 09/12/2026) ----------------
# Chaque prise en charge recue (115, Departement, Prefecture) pour quelqu'un qui n'est pas a l'hotel devient une reservation
# dans Amenitiz, faite par le robot de Chrome (connexion Amenitiz de l'ordinateur), avec la chambre choisie ici,
# le nombre de nuits de l'e-mail et le commentaire « N° // 115 » (ou Conseil Departemental, ou Prefecture).
# Le robot verifie d'abord dans Amenitiz que la personne n'y est pas deja (jamais de doublon).
CHAMBRES_SOCIAL = [156, 155, 154, 157, 153, 150, 149, 148, 147, 146, 145, 144, 142, 141, 140, 101, 102, 103, 104]  # (ancienne liste, plus utilisee)
# 14/12/2026 (Ivo) : la chambre suit le nombre de personnes, comme les regles des chambres (chambres.py) :
#  1-2 pers. -> Superieure ; 3 -> Triple (101-103) ; 4 -> Familiale (104, 153, 105, 106) ; 5 et plus -> 161.
#  30/12/2026 (Ivo) : 5 personnes et plus -> bungalow 161 (4 places + berceau, « chambre low cost »). JAMAIS la 151 : elle est pour les clients.
#  Si complet, on monte d'une taille (jamais plus petit). Aucun autre bungalow, jamais de Premium (139/143).
#  Une chambre est prise si elle est occupee sur UNE des nuits (toutes les reservations, meme a venir, envoyees par Pamiers).
SOC_SUP = [156, 155, 154, 157, 150, 149, 148, 147, 146, 145, 144, 142, 141, 140]
SOC_TRI = [103, 101, 102]; SOC_FAM = [104, 153, 105, 106]; SOC_F5 = [161]
def chaine_social(personnes):
    if personnes <= 2: return [SOC_SUP, SOC_TRI, SOC_FAM]
    if personnes == 3: return [SOC_TRI, SOC_FAM]
    if personnes == 4: return [SOC_FAM, SOC_F5]
    return [SOC_F5]
LIBELLE = {"115": "Facture Sandra 115", "CD": "Conseil Départemental // Facture Sandra Conseil Départemental", "PREF": "Préfecture"}
MOIS = {"janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12}

def lire_texte_libre(e):
    """E-mail du Departement / de la Prefecture : nom (Mme / M. X) et date de fin (« jusqu'au 17 decembre », ou une date)."""
    t = e.get("objet", "") + " \n " + e.get("texte", "")[:2500] + " " + " ".join(e.get("pdf_texte", []))[:2000]
    t = dates_barres(t); n = norm(t)
    nom = None
    m = re.search(r"\b(?i:mme|madame|mr|m\.|monsieur|mlle)\s+([A-ZÀ-Ü][A-ZÀ-Ü'\-]{2,}(?:\s+[A-ZÀ-Ü][A-ZÀ-Ü'\-]{2,})?)", t) or \
        re.search(r"\b(?i:mme|madame|mr|monsieur|mlle)\s+([A-ZÀ-Ü][a-zà-ÿ'\-]{2,})", t)
    if m: nom = m.group(1).strip()
    fin = None
    an = int(e["quand"][:4]); recu = date.fromisoformat(e["quand"][:10])
    m = re.search(r"jusqu.?(?:au|a)\s+(?:\w+\s+)?(\d{1,2})\s+([a-z]+)(?:\s+(\d{4}))?", n)
    if m and m.group(2) in MOIS:
        a = int(m.group(3) or an); fin = date(a, MOIS[m.group(2)], int(m.group(1)))
        if fin < recu: fin = date(a + 1, fin.month, fin.day)
    if not fin:
        m = re.search(r"(?:jusqu.?(?:au|a)|au)\s+(\d\d/\d\d/\d{4})", n)
        if m: fin = jour(m.group(1))
    debut = recu
    m = re.search(r"(?:du|a partir du|des le)\s+(?:\w+\s+)?(\d{1,2})\s+([a-z]+)(?:\s+(\d{4}))?\s+(?:au|jusqu)", n)
    if m and m.group(2) in MOIS:
        try: debut = date(int(m.group(3) or an), MOIS[m.group(2)], int(m.group(1)))
        except Exception: pass
    enfants = len(re.findall(r"\benfants?\b|\bbebe\b|\bnourrisson\b", n)) > 0
    return {"nom": nom, "du": debut, "au": fin, "enfant": enfants}

def occupation():
    """Chambres occupees (n, arrivee, depart) de toutes les reservations de La Rocade (ecrit par chambres.py a chaque envoi de Pamiers)."""
    occ = []
    for n, a, b in lire("/data/chambres/occupation.json", []):
        try: occ.append((int(n), date.fromisoformat(a), date.fromisoformat(b)))
        except Exception: pass
    if occ: occ += __import__("vente_directe").occupation_en_plus()   # 01/01/2027 : chambres en train d'etre payees sur notre site
    return occ

def chambre_libre(presents, deja_pris, du=None, au=None, personnes=1):
    """deja_pris : [(n, du, au)] choisis dans ce meme passage."""
    occ = occupation() + [x for x in deja_pris if isinstance(x, tuple)]
    if not occupation():  # secours : clients presents seulement
        for c in presents:
            for x in re.findall(r"(?<!\d)(1\d\d)(?!\d)", re.sub(r"(?i)an[cs]ien+\s*\d{3}", "", c.get("commentaire", ""))):
                occ.append((int(x), date.min, date.max))
    du = du or date.today(); au = au or du + timedelta(days=1)
    libre = lambda n: not any(x == n and du < b and a < au for x, a, b in occ)
    for g in chaine_social(personnes):
        for n in g:
            if libre(n): return n
    return None

def partis_par_ivo():
    """21/12/2026 : clients qu'Ivo a dit partis (ordres « depart » de Claude) -> {mot du nom: date de l'ordre}.
    Un e-mail 115 plus ancien que l'ordre ne doit jamais recreer leur sejour."""
    dc = lire(chemin("departs-claude.json"), {}); refs = {str(v.get("ref")): (v.get("quand_ordre") or "") for v in dc.values() if v.get("ref")}
    if not refs: return {}
    d = lire("/data/restaurant/arrivees.json", {}); out = {}
    for liste in d.values():
        if not isinstance(liste, list): continue
        for a in liste:
            if isinstance(a, dict) and str(a.get("id")) in refs:
                for m in mots(a.get("nom", "") + " " + a.get("entreprise", "")) - GENERIQUES: out[m] = refs[str(a.get("id"))] or date.today().isoformat()
    old = lire(chemin("partis-mots.json"), {}); old.update(out); ecrire(chemin("partis-mots.json"), old)
    return old

def creations(mails, presents, auj):
    partis = partis_par_ivo()
    """Liste des reservations a creer (cle unique : jamais deux fois la meme)."""
    faits = set(lire(chemin("faits.json"), [])); robot = lire(chemin("robot.json"), {})
    pris, out, pb = [], [], []
    annules = annulations(mails)
    for e in mails:
        if e["quand"][:10] < (auj - timedelta(days=10)).isoformat() or e.get("arret"): continue
        cas = []
        if e["organisme"] == "115":
            for f in e.get("fiches", []):
                du, au = jour(f.get("du", "")), jour(f.get("au", ""))
                if du and not au and f.get("nouvel_ordre"): au = fin_nouvel_ordre(du)  # « jusqu'a nouvel ordre »
                if not (du and au and f.get("personnes")):
                    # 30/12/2026 : une fiche illisible n'est plus JAMAIS sautee en silence (Ivo prevenu, sauf si la personne est deja a l'hotel)
                    connus = set().union(*[set(p["mots"]) for p in presents]) if presents else set()
                    lus = mots(" ".join(p["nom"] for p in f.get("personnes") or []) + " " + re.sub(r"(?i)resa|\.pdf|famille|couple", " ", f.get("fichier", "")))
                    if (f.get("fichier") or f.get("personnes")) and "oriente" in norm(" ".join(e.get("pdf_texte", []))) and not lus & connus:
                        manque = "le nom" if not f.get("personnes") else "la date d'arrivée" if not du else "la date de fin"
                        pb.append({"cle": f"fiche-{e['id']}-{f.get('fichier', '')}", "texte": f"⛔ 115 : fiche « {f.get('fichier') or '?'} » du {e['quand'][8:10]}/{e['quand'][5:7]} : je n'ai pas pu lire {manque}. RÉSERVATION PAS FAITE, à faire à la main."})
                    continue
                p = f["personnes"][0]
                cas.append({"nom": p["nom"], "prenom": p.get("prenom", ""), "du": du, "au": au,
                            "enfants": sum(1 for x in f["personnes"][1:] if (x.get("age") or "").replace(",", ".").split(".")[0].isdigit() and int((x.get("age") or "0").replace(",", ".").split(".")[0]) < 18),
                            "adultes": 1 + sum(1 for x in f["personnes"][1:] if not ((x.get("age") or "").replace(",", ".").split(".")[0].isdigit() and int((x.get("age") or "0").replace(",", ".").split(".")[0]) < 18))})
        else:
            x = lire_texte_libre(e)
            if x["nom"] and not x["au"] and e["quand"][:10] >= (auj - timedelta(days=1)).isoformat() and \
                    re.search(r"prise en charge|mise a l.abri|accueil|heberg|ce soir|cette nuit|en urgence", norm(e["objet"] + " " + e["texte"][:1500])):
                x["au"] = x["du"] + timedelta(days=1)  # pas de date de fin : 1 nuit, Ivo est prevenu ; une prolongation viendra par e-mail
            if x["nom"] and x["au"]: cas.append({"nom": x["nom"], "prenom": "Mme" if re.search(r"\b(mme|madame)\b", norm(e["texte"] + e["objet"])) else "M.", "du": x["du"], "au": x["au"], "adultes": 1, "enfants": 1 if x["enfant"] else 0})
            elif re.search(r"accueil|mise a l.abri|prise en charge|heberg", norm(e["objet"] + e["texte"][:500])) and \
                    not any(mots(e["objet"] + " " + e["texte"][:1500]) & set(p["mots"]) for p in presents):  # personne deja a l'hotel : rien a creer
                pb.append({"cle": f"illisible-{e['id']}", "texte": f"{e['organisme']} : e-mail du {e['quand'][:10]} « {e['objet'][:80]} » : je n'ai pas pu lire le nom ou la date de fin. Réservation à créer à la main si besoin."})
        for c in cas:
            if c["au"] <= auj: continue  # sejour deja fini
            if any(annules.get(n, "") > e["quand"] for n in mots(c["nom"])): continue  # annule par un e-mail plus recent
            if any(mots(c["nom"]) & set(p["mots"]) for p in presents): continue  # deja a l'hotel
            if any(partis.get(m, "") >= e["quand"][:10] for m in mots(c["nom"])): continue  # Ivo a dit « parti » apres cet e-mail
            cle = f"creer-{e['organisme']}-{norm(c['nom']).replace(' ', '')}-{c['du']}-{c['au']}"
            if cle in faits or cle in robot and robot[cle].get("ok"): continue
            if any(o["cle"] == cle for o in out): continue
            arrivee = max(c["du"], auj)
            nbp = max(1, c.get("adultes", 1)) + c.get("enfants", 0)
            # 24/12/2026 (Ivo) : prolongation -> meme chambre, on ne demenage pas la personne
            meme = None
            try:
                import chambres as C
                meme = C.chambre_prolongation(c["nom"], c["prenom"], arrivee)
            except Exception: pass
            ch = meme if meme else chambre_libre(presents, pris, arrivee, c["au"], nbp)
            if not ch:
                # 30/12/2026 : pas de chambre 115 libre -> on ne prend jamais une chambre des clients (151) ; souvent la personne est deja notee sans son nom
                pb.append({"cle": f"sans-chambre-{cle}", "texte": f"🛏️ {e['organisme']} : {c['nom']} {c['prenom']} ({nbp} pers., {fr(arrivee)} → {fr(c['au'])}) : " + (f"la 161 est déjà prise à ces dates. Déjà notée sans son nom ? " if nbp >= 5 else "aucune chambre libre. ") + "RÉSERVATION PAS FAITE, à régler."})
                continue
            pris.append((ch, arrivee, c["au"]))
            out.append({"type": "creer", "cle": cle, "organisme": e["organisme"], "nom": c["nom"].upper(), "prenom": c["prenom"],
                        "arrivee": arrivee.isoformat(), "depart": c["au"].isoformat(), "nuits": (c["au"] - arrivee).days,
                        "adultes": max(1, c.get("adultes", 1)), "enfants": c.get("enfants", 0), "chambre": ch, "personnes": nbp,
                        "commentaire": f"{ch} OK // {'CHAMBRE LOW COST // ' if ch == 161 else ''}{LIBELLE[e['organisme']]} // {c['nom'].upper()} {c['prenom']}{' // prolongation, même chambre' if meme else ''} // créé auto (e-mail du {e['quand'][8:10]}/{e['quand'][5:7]})",
                        "email": e["objet"][:100]})
    return out, pb

def mails_gmx():
    """E-mails du Departement / 115 / Prefecture arrives sur les boites GMX de l'hotel (hotelrocade@gmx.fr et ses boites ramassees).
    Regle d'Ivo (12/12/2026) : le Conseil Departemental ecrit aussi sur hotelrocade@gmx.fr. Le pont de Pamiers ne donne pour
    l'instant que l'expediteur, le titre et la date (pas le texte) : on travaille avec ca."""
    import email.utils
    out = []
    for x in lire(os.path.join(os.path.dirname(DATA), "gmx-attente.json"), []):
        t = norm((x.get("de") or "") + " " + (x.get("objet") or ""))
        org = None
        for o, doms in EXPEDITEURS.items():
            if any(d in t for d in doms): org = o
        if not org:
            if re.search(r"conseil departemental|departement de l.ariege|\bcd\s?09\b|aide sociale a l.enfance|\base\b|mise a l.abri|centre local", t): org = "CD"
            elif re.search(r"\b115\b|siao|herisson", t): org = "115"
            elif re.search(r"prefecture|pref.?09", t): org = "PREF"
        if not org: continue
        try: q = email.utils.parsedate_to_datetime(x.get("date", "")).astimezone().strftime("%Y-%m-%d %H:%M")
        except Exception: continue
        obj = x.get("objet") or ""
        out.append({"id": "gmx-" + str(x.get("id", ""))[:120], "organisme": org, "quand": q, "objet": obj, "de": x.get("de", ""), "texte": obj,
                    "fiches": [], "dates": [], "pdf_texte": [], "arret": org == "115" and bool(re.search(r"\bsortie\b|fin de prise en charge|\bannul", norm(obj))), "gmx": True})
    return out

# ---------------- Controle ----------------
def controler(r, lire_mails=True):
    # Une seule fois (12/12/2026) : relire les e-mails du 115 des 10 derniers jours pour garder le texte des fiches (repas pris en charge)
    # 13/12/2026 : on relit 45 jours de fiches du 115 pour lire les cases cochees (repas) avec cases.py
    if lire_mails and not os.path.exists(chemin("relu-115-cases")):
        lim = (date.today() - timedelta(days=45)).isoformat()
        em = lire(chemin("emails.json"), [])
        ecrire(chemin("emails.json"), [e for e in em if not (e.get("organisme") == "115" and e.get("quand", "") >= lim)])
        open(chemin("relu-115-cases"), "w").write(date.today().isoformat())
        open(chemin("relire-jours"), "w").write("46")
        open(chemin("relu-115-repas2"), "w").write(date.today().isoformat())
    if lire_mails and not os.path.exists(chemin("relu-115-repas2")):
        lim = (date.today() - timedelta(days=9)).isoformat()
        em = lire(chemin("emails.json"), [])
        ecrire(chemin("emails.json"), [e for e in em if not (e.get("organisme") == "115" and e.get("quand", "") >= lim)])
        open(chemin("relu-115-repas2"), "w").write(date.today().isoformat())
    # Une seule fois (30/12/2026) : relire les fiches du 115 des 10 derniers jours dont la date n'avait pas ete lue (tirets)
    if lire_mails and not os.path.exists(chemin("relu-115-tirets")):
        lim = (date.today() - timedelta(days=9)).isoformat()
        em = lire(chemin("emails.json"), [])
        ecrire(chemin("emails.json"), [e for e in em if not (e.get("organisme") == "115" and e.get("quand", "") >= lim and any(not f.get("du") for f in e.get("fiches", [])))])
        open(chemin("relu-115-tirets"), "w").write(date.today().isoformat())
    premier = not lire(chemin("emails.json"), [])
    nouveaux = scanner(r) if lire_mails else []
    if premier: nouveaux = []  # premier passage : on ne renvoie pas 4 mois d'e-mails a Ivo
    mails = lire(chemin("emails.json"), []) + mails_gmx()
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
        elif c["organisme"] == "CD" and depart != PROLONGES and fin_pec and fin_pec >= auj and not (fin_pec <= depart <= fin_pec + timedelta(days=1)):
            problemes.append({"cle": f"cd-{c.get('id')}-{fin_pec}-{depart}", "texte": f"Département : pour {qui} (chambre {c['chambre']}), la dernière date lue dans les e-mails est le {fr(fin_pec)}, mais le départ dans Amenitiz est le {fr(depart)}. À vérifier (fin de prise en charge ou prolongation ?)."})
    # Prises en charge recues pour quelqu'un qui n'est pas a l'hotel
    recherches = lire(chemin("recherches.json"), {}); chercher, trouves = [], []
    for e in mails:
        if e["quand"][:10] < (auj - timedelta(days=7)).isoformat(): continue
        for f in e.get("fiches", []):
            du = jour(f.get("du", ""))
            if not du or du > auj or not f.get("personnes"): continue
            n = mots(f["personnes"][0]["nom"])
            if not any(n & set(c["mots"]) for c in presents if c["organisme"] == "115"):
                # 10/12/2026 : le Coeur demande au robot Amenitiz de chercher ce nom dans TOUTES les reservations (meme passees)
                nom, prenom = f["personnes"][0]["nom"], f["personnes"][0]["prenom"]
                au = jour(f.get("au", "")) or (du + timedelta(days=1))
                kc = f"cherche-{e['id'][-12:]}-{norm(nom)[:20]}"
                res = recherches.get(kc)
                base = f"115 : prise en charge reçue pour {nom} {prenom} (du {f.get('du')} au {f.get('au')})"
                if res and res.get("ok"):
                    if res.get("trouve"):
                        b = res["trouve"][0]
                        trouves.append(f"{base} : bien dans Amenitiz (réf. {b.get('ref')}, chambre {b.get('chambre') or '?'}, du {'/'.join(reversed(str(b.get('arrivee','?')).split('-')))} au {'/'.join(reversed(str(b.get('depart','?')).split('-')))}).")
                    else:
                        problemes.append({"cle": f"absent-{e['id']}-{nom}", "texte": f"{base} : le robot a cherché dans tout Amenitiz, AUCUNE réservation à ce nom pour ces dates. Personne pas venue ? Si oui, rien à facturer et prévenir le 115."})
                    continue
                if du <= auj:
                    chercher.append({"cle": kc, "nom": nom, "arrivee": du.isoformat(), "depart": au.isoformat()})
                problemes.append({"cle": f"absent-{e['id']}-{nom}", "texte": f"{base}, mais pas parmi les clients présents aujourd'hui. 🤖 Le robot Amenitiz va chercher dans toutes les réservations (même passées)."})
        if re.search(r"\bmodif", norm(e["objet"])) and e["organisme"] == "115":
            for c in presents:
                if concerne(e, c):
                    problemes.append({"cle": f"modif-{e['id']}-{c.get('id')}", "texte": f"✏️ 115 : réservation MODIFIÉE pour {(c.get('entreprise') or c.get('nom') or '?')} (chambre {c['chambre']}) le {e['quand'][:10]} : « {e['texte'][:160]} ». Mettre à jour le commentaire (repas) pour la facture."})
        if e["reclame_facture"]:
            problemes.append({"cle": f"facture-{e['id']}", "texte": f"🧾 {e['organisme']} réclame une facture ({e['quand'][:10]}) : « {e['objet'][:90]} ». Il faut la faire et l'envoyer."})
    faits = set(lire(chemin("faits.json"), []))
    actions = [a for a in actions if a["cle"] not in faits]
    # 115 : e-mail d'arret -> le robot met le depart (au plus tot aujourd'hui : Amenitiz refuse le passe)
    for c in presents:
        if c["organisme"] != "115": continue
        les = [e for e in mails if concerne(e, c)]
        pec_ = [(e, f) for e in les for f in e.get("fiches", []) if f.get("au")]
        der = max(pec_, key=lambda x: (jour(x[1]["au"]) or date.min, x[0]["quand"]), default=None)
        arr = next((e for e in sorted(les, key=lambda e: e["quand"], reverse=True) if e["arret"]), None)
        if not arr or (der and arr["quand"] < der[0]["quand"]): continue
        d_arr = max([jour(x) for x in arr.get("dates", []) if jour(x)] or [auj])
        dep = jour(c.get("depart", ""))
        if dep and dep > max(d_arr, auj):
            k = f"arret-{c.get('id')}-{arr['id'][-12:]}"
            if k not in faits:
                actions.append({"cle": k, "id": c.get("id"), "qui": (c.get("entreprise") or c.get("nom") or "?"), "chambre": c["chambre"], "avant": fr(dep), "apres": fr(max(d_arr, auj)),
                                "lien": "", "pourquoi": f"115 : e-mail d'arrêt du {arr['quand'][:10]} (fin le {fr(d_arr)})" + (" — Amenitiz refuse les dates passées : départ mis à aujourd'hui" if d_arr < auj else "")})
    # 21/12/2026 : ordres « depart » de Claude (demande d'Ivo) : {"id", "type": "depart", "chambre": "101", "date": "AAAA-MM-JJ"}
    # -> le robot de Pamiers met le depart Amenitiz a cette date (jamais dans le passe) pour le sejour en cours dans cette chambre.
    dc = lire(chemin("departs-claude.json"), {})
    def iso(t):
        try: return date.fromisoformat(str(t)[:10])
        except Exception: return None
    try:
        import chambres as C
        rm = lire("/data/chambres/resas-min.json", [])
        for o in C.ordres_claude():
            if o.get("type") != "depart" or (dc.get(o["id"]) or {}).get("ok"): continue
            ch = str(o.get("chambre", "")).strip(); cible = max(iso(o.get("date")) or auj, auj); d_ordre = str(o.get("date") or auj.isoformat())[:10]
            en_cours = [r for r in rm if ch.isdigit() and int(ch) in r.get("n", []) and iso(r["ci"]) and iso(r["co"]) and iso(r["ci"]) <= cible <= iso(r["co"]) and iso(r["ci"]) < auj + timedelta(days=1)]
            en_cours = [r for r in en_cours if iso(r["ci"]) < cible] or en_cours
            if not en_cours:
                dc[o["id"]] = {"ok": False, "info": f"aucun séjour en cours trouvé dans la chambre {ch}", "quand": datetime.now().strftime("%d/%m %H:%M")}
                problemes.append({"cle": f"depart-introuvable-{o['id']}", "texte": f"🧳 Départ demandé pour la chambre {ch} : aucun séjour en cours trouvé dans Amenitiz pour cette chambre."})
                continue
            r = max(en_cours, key=lambda r: r["ci"]); co = iso(r["co"])
            if co <= cible:
                dc[o["id"]] = {"ok": True, "ref": r["id"], "quand_ordre": d_ordre, "info": f"chambre {ch} : départ déjà le {fr(co)}", "quand": datetime.now().strftime("%d/%m %H:%M")}; continue
            k = f"dep-{o['id']}"
            if k in faits:
                dc[o["id"]] = {"ok": True, "ref": r["id"], "quand_ordre": d_ordre, "info": f"chambre {ch} : départ mis au {fr(cible)} (avant {fr(co)})", "quand": datetime.now().strftime("%d/%m %H:%M")}; continue
            rb = (lire(chemin("robot.json"), {}).get(k) or {})
            dc[o["id"]] = {"ok": False, "ref": r["id"], "quand_ordre": d_ordre, "info": f"chambre {ch} : en attente du robot ({fr(co)} → {fr(cible)})" + (f" — dernier essai {rb.get('quand')} : {rb.get('info')} ({rb.get('essais')} échec(s))" if rb else ""), "quand": datetime.now().strftime("%d/%m %H:%M")}
            if rb.get("essais", 0) >= 3: problemes.append({"cle": f"depart-ko-{o['id']}", "texte": f"🧳 Le robot n'arrive pas à mettre le départ de la chambre {ch} à aujourd'hui : {rb.get('info')}"})
            actions.append({"cle": k, "id": r["id"], "qui": f"chambre {ch}", "chambre": ch, "avant": fr(co), "apres": fr(cible), "lien": "",
                            "pourquoi": "demande d'Ivo : client parti"})
    except Exception as x: problemes.append({"cle": f"departs-err-{auj}", "texte": f"Départs demandés : erreur du Cœur ({x})"})
    ecrire(chemin("departs-claude.json"), dc)
    # Un client qu'Ivo a dit parti : le Coeur ne doit JAMAIS reculer son depart (regle 115 « reculer au 1er du mois »)
    partis = {str(v.get("ref")) for v in dc.values() if v.get("ref")}
    actions = [a for a in actions if not (a["cle"].startswith("recul-") and str(a.get("id")) in partis)]
    a_creer, pb_creer = creations(mails, presents, auj)
    problemes += pb_creer
    try:
        import chambres as C
        problemes += C.problemes()
    except Exception as x: problemes.append({"cle": f"chambres-err-{auj}", "texte": f"Attribution des chambres : erreur du Cœur ({x})"})
    # Surveillance des robots : des reservations attendent, mais aucun robot n'est passe depuis 1 heure
    bc = lire(chemin("robots-contact.json"), {})
    if a_creer and (not bc or time.time() - max(bc.values()) > 3600):
        problemes.append({"cle": f"robot-absent-{auj}", "texte": "🤖 Des réservations attendent d'être créées, mais aucun robot Amenitiz n'est passé depuis plus d'une heure (ordinateur de l'étage ou de Pamiers éteint, ou Chrome fermé / déconnecté d'Amenitiz)."})
    etat = {"controle": datetime.now().strftime("%d/%m/%Y %H:%M"), "actions": actions, "creer": a_creer, "chercher": chercher, "trouves": trouves, "robot_fait": lire(chemin("etat.json"), {}).get("robot_fait", [])[-30:], "problemes": problemes, "fiches": sorted(fiches, key=lambda f: (f["organisme"], f["chambre"])),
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
    cr = lire(chemin("crees.json"), []); neuf_c = [x for x in cr if "cree-" + x.get("cle", "") not in deja]
    if neuf_c:
        lignes.append("\n🆕 Réservations faites tout seul dans Amenitiz (d'après les e-mails) :")
        lignes += [f"- {'✅' if x.get('ok') else '❌ PAS FAIT'} {x.get('nom')} {x.get('prenom', '')} ({x.get('organisme')}) — chambre {x.get('chambre') or '?'} — {x.get('nuits')} nuit(s) — {x.get('info', '')}" for x in neuf_c]
    if not (neuf_a or neuf_p or neuf_c):
        ecrire(chemin("deja_signale.json"), list(deja)[-3000:]); return "rien de nouveau"
    envoyer_mail(r, pour, f"Projet 2027 : 115 / Département — {len(neuf_a)} date(s) à changer, {len(neuf_p)} point(s) à regarder",
                 "Bonjour Ivo,\n\n" + "\n".join(lignes) + "\n\nTout le détail, avec un bouton « Fait » pour chaque changement :\nhttps://200-234-73-222.sslip.io/pec\n\nLe serveur Projet 2027")
    ecrire(chemin("deja_signale.json"), list(deja | {a["cle"] for a in neuf_a} | {p["cle"] for p in neuf_p} | {"cree-" + x.get("cle", "") for x in neuf_c})[-3000:])
    return f"{len(neuf_a)} date(s) à changer, {len(neuf_p)} point(s) signalés à Ivo"
