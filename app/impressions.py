# Projet 2027 - « Imprimante Rocade » (19/12/2026, demande d'Ivo)
# Pour imprimer un document sur la Brother de La Rocade (Pamiers), il suffit d'envoyer un e-mail :
#   - a : comptabilite.larocade@gmail.com (la boite que le Coeur lit)
#   - objet : contient « IMPRIMANTE ROCADE »
#   - pieces jointes : les PDF a imprimer (une fois chacun ; « 2 exemplaires » dans l'objet ou le texte = 2 fois, 5 maximum)
# Seules les boites d'Ivo sont acceptees (adresse Gmail verifiee par Google : DMARC « pass »), sinon rien n'est imprime.
# Le Coeur garde les PDF dans /data/impressions (JAMAIS dans le depot public : fiches de paye, etc.),
# le pont de Pamiers (app/bras/pont-serveur.ps1) les telecharge, les imprime sur la Brother et rend le resultat.
# Ivo recoit un e-mail « ✅ imprime » ; si l'impression traine ou echoue, il est prevenu (controle automatique).
# 19/12/2026 (soir) : aussi les imprimantes de La Metairie (Cordes) :
#   « IMPRIMANTE METAIRIE RECEPTION » (ordinateur du rez-de-chaussee) et « IMPRIMANTE METAIRIE ETAGE » (premier etage).
#   Ces ordinateurs n'ont pas le pont : c'est le petit programme app/bras/imprimante.ps1 (lance par le gardien) qui vient
#   chercher ses documents et imprime sur l'imprimante par defaut de l'ordinateur. Il s'inscrit une seule fois avec une cle
#   qu'il cree lui-meme (jamais dans le depot) ; ensuite le Coeur refuse toute autre cle pour cet ordinateur.
# 28/12/2026 (Ivo) : « BUREAU METAIRIE RECEPTION – Nom du dossier » (ou ETAGE) dans l'objet : les PDF ne sont pas imprimes, ils sont ranges
#   dans un dossier du Bureau de cet ordinateur. Texte « session: Nom Windows » : seulement sur le Bureau de cette session (documents personnels).
import email, email.header, email.utils, hashlib, imaplib, json, os, re, secrets, threading, time, unicodedata
from datetime import date, datetime, timedelta

DOSSIER = "/data/impressions"
VUS = os.path.join(DOSSIER, "emails-vus.json")
MOT_CLE = "IMPRIMANTE"
MOT_BUREAU = "BUREAU METAIRIE"
PAMIERS = "DESKTOP-K6P91AR"
# poste (nom Windows) -> nom lisible ; La Rocade passe par le pont (pont-serveur.ps1), les autres par imprimante.ps1
POSTES = {PAMIERS: "La Rocade (Pamiers)", "HOTELMETAIRIE": "La Métairie réception", "DESKTOP-TKO2OLM": "La Métairie 1er étage"}
# 26/12/2026 (Ivo) : 5 imprimantes prevues a La Rocade. La 1re est la Brother du bureau (PAMIERS ci-dessus) ; ces 4-la n'ont pas d'ordinateur :
# le Coeur leur parle directement (impression_directe.py). Volontairement HORS de POSTES : personne ne peut s'inscrire a leur place.
DIRECTES = {"ROCADE-FACTURES": "La Rocade réception (factures)", "ROCADE-TICKETS-RECEPTION": "La Rocade réception (tickets)",
            "ROCADE-TICKETS-BAR": "La Rocade bar (tickets)", "ROCADE-5": "La Rocade 5e imprimante"}
NOMS = {**POSTES, **DIRECTES}
POSTES_F = os.path.join(DOSSIER, "postes.json")
EXPEDITEURS = {"pic09100@gmail.com", "cordes81170@gmail.com", "81170cordes@gmail.com", "hotellarocade@gmail.com",
               "comptabilite.larocade@gmail.com", "75sopea@gmail.com", "maseho81170@gmail.com"}
MAX_PDF = 20                 # par e-mail
MAX_OCTETS = 15 * 1024 * 1024
ATTENTE_ALERTE = 15 * 60     # secondes : au-dela, Ivo est prevenu
VERROU = threading.RLock()   # 25/12/2026 : lectures/ecritures de postes.json et travaux.json une par une (sinon une cle d'ordinateur pouvait se perdre)


def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d


def ecrire(f, v):
    os.makedirs(DOSSIER, exist_ok=True)
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)


def dec(v):
    out = ""
    for t, enc in email.header.decode_header(v or ""):
        out += t.decode(enc or "utf-8", "replace") if isinstance(t, bytes) else t
    return out


def sans_accents(t): return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn")


def nom_propre(n):
    n = sans_accents(os.path.basename(n or "document.pdf"))
    n = re.sub(r"[^\w\-. ()]", "_", n).strip(" .") or "document.pdf"
    if not n.lower().endswith(".pdf"): n += ".pdf"
    return n[:120]


def expediteur_sur(msg):
    """Adresse d'Ivo ET verifiee par Google (DMARC pass) : sinon on n'imprime rien."""
    de = email.utils.parseaddr(dec(msg.get("From")))[1].lower()
    if de not in EXPEDITEURS: return None
    auth = " ".join(str(x) for x in (msg.get_all("Authentication-Results") or [])).lower()
    if "dmarc=pass" not in auth or "header.from=gmail.com" not in auth: return None
    return de


def destination(objet):
    """Quelle imprimante ? d'apres l'objet de l'e-mail. None si on ne comprend pas."""
    o = " " + re.sub(r"[^A-Z0-9]+", " ", sans_accents(objet).upper()) + " "
    if " ROCADE " in o or " PAMIERS " in o:
        if " RECEPTION " in o and "ROCADE-FACTURES" in lire(os.path.join(DOSSIER, "directe.json"), {}): return "ROCADE-FACTURES"
        return PAMIERS
    if " METAIRIE " in o or " CORDES " in o:
        if re.search(r" (ETAGE|HAUT|1ER|PREMIER|1 ER) ", o): return "DESKTOP-TKO2OLM"
        if re.search(r" (RECEPTION|BAS|REZ|ACCUEIL) ", o): return "HOTELMETAIRIE"
    return None


def nombre_copies(texte):
    m = re.search(r"\b([1-5])\s*(?:x\b|fois\b|exemplaires?\b|copies?\b)", sans_accents(texte or "").lower())
    return int(m.group(1)) if m else 1


def travaux(): return lire(os.path.join(DOSSIER, "travaux.json"), [])


def releve(r):
    """Lit la boite du Coeur, garde les PDF des e-mails « IMPRIMANTE ROCADE » d'Ivo. Renvoie un petit resume."""
    os.makedirs(DOSSIER, exist_ok=True)
    vus = lire(VUS, []); tr = []; nouveaux = refuses = 0
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")
        M.select(tous, readonly=True)
        depuis = (date.today() - timedelta(days=2)).strftime("%d-%b-%Y")
        liste = []
        for mot in (MOT_CLE, MOT_BUREAU):
            typ, ids = M.search(None, f'(SINCE {depuis} SUBJECT "{mot}")')
            liste += [i for i in (ids[0].split() if ids and ids[0] else []) if i not in liste]
        for i in liste:
            typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
            mid = email.message_from_bytes(d[0][1]).get("Message-ID", "").strip() or f"sans-id-{i.decode()}"
            if mid in vus: continue
            typ, d = M.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(d[0][1]); vus.append(mid)
            objet = dec(msg.get("Subject"))
            bureau = sans_accents(objet).upper().strip().startswith(MOT_BUREAU)
            if MOT_CLE not in sans_accents(objet).upper() and not bureau: continue
            de = expediteur_sur(msg)
            if not de: refuses += 1; continue
            poste = destination(objet)
            texte = ""
            for p in msg.walk():
                if p.get_content_type() == "text/plain" and not p.get_filename():
                    try: texte += p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
                    except Exception: pass
            copies = nombre_copies(objet + " " + texte[:500])
            range_ = {}
            if bureau:
                d_ = re.split(r"\s[-–—]\s|\s*:\s*", objet, maxsplit=1); s_ = re.search(r"(?im)^\s*session\s*:\s*(.+?)\s*$", texte)
                range_ = {"dossier": (re.sub(r"[^\w\- ()]", "_", sans_accents(d_[1] if len(d_) > 1 else "")).strip() or "Documents du Coeur")[:80], "session": (s_[1] if s_ else "")[:60]}
            lot = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(mid.encode()).hexdigest()[:6]
            n = 0
            if not poste:
                tr.append({"id": f"{lot}-0", "lot": lot, "nom": "(imprimante inconnue)", "sha": "", "copies": 0, "etat": "erreur", "recu": time.time(), "de": de,
                           "objet": objet[:150], "poste": "", "info": "Je n'ai pas compris quelle imprimante : écrire dans l'objet « IMPRIMANTE ROCADE », « IMPRIMANTE METAIRIE RECEPTION » ou « IMPRIMANTE METAIRIE ETAGE »"})
                continue
            for p in msg.walk():
                fn = dec(p.get_filename() or "")
                if not fn or not (fn.lower().endswith(".pdf") or p.get_content_type() == "application/pdf"): continue
                b = p.get_payload(decode=True) or b""
                if not b.startswith(b"%PDF") or len(b) > MAX_OCTETS or n >= MAX_PDF: continue
                n += 1; jid = f"{lot}-{n}"
                with open(os.path.join(DOSSIER, jid + ".pdf"), "wb") as h: h.write(b)
                tr.append({"id": jid, "lot": lot, "nom": nom_propre(fn), "sha": hashlib.sha256(b).hexdigest(), "copies": copies,
                           "etat": "a_imprimer", "recu": time.time(), "de": de, "objet": objet[:150], "poste": poste, "info": "", **range_})
            if n == 0:
                tr.append({"id": f"{lot}-0", "lot": lot, "nom": "(aucun PDF)", "sha": "", "copies": 0, "etat": "erreur", "recu": time.time(),
                           "de": de, "objet": objet[:150], "poste": poste, "info": "Aucun PDF en pièce jointe dans l'e-mail"})
            nouveaux += n
    ecrire(VUS, vus[-2000:])
    with VERROU: ecrire(os.path.join(DOSSIER, "travaux.json"), (travaux() + tr)[-500:])
    return nouveaux, refuses


def poste_de(t): return t.get("poste") or PAMIERS


def pour_pont(poste=PAMIERS, bureau=False, session=""):
    """Documents pour cet ordinateur. Ceux a ranger sur le Bureau : seulement au programme qui sait le faire, dans la bonne session Windows."""
    l = [t for t in travaux() if t["etat"] == "a_imprimer" and poste_de(t) == poste]
    return [{k: t[k] for k in ("id", "nom", "sha", "copies", "dossier") if k in t} for t in l
            if not t.get("dossier") or (bureau and (not t.get("session") or t["session"].lower() == str(session).lower()))]


def pdf(jid, poste=PAMIERS):
    if not re.fullmatch(r"[\w\-]+", jid or ""): return None
    t = next((x for x in travaux() if x["id"] == jid and x["etat"] == "a_imprimer" and poste_de(x) == poste), None)
    if not t: return None
    try:
        with open(os.path.join(DOSSIER, jid + ".pdf"), "rb") as h: return h.read()
    except Exception: return None


def postes(): return lire(POSTES_F, {})


def _inscrire(pc, cle):
    """Premiere visite d'un ordinateur de La Metairie : il donne sa cle (creee par lui). Ensuite on n'accepte plus qu'elle."""
    pc = str(pc or "").upper()
    if pc not in POSTES or pc == PAMIERS or not re.fullmatch(r"[A-Za-z0-9]{32,80}", cle or ""): return False
    ps = postes(); h = hashlib.sha256(cle.encode()).hexdigest()
    if pc in ps and ps[pc].get("cle_sha"): return ps[pc]["cle_sha"] == h
    ps[pc] = {"cle_sha": h, "inscrit": datetime.now().strftime("%d/%m/%Y %H:%M")}; ecrire(POSTES_F, ps); return True


def cle_ok(pc, cle):
    pc = str(pc or "").upper(); e = postes().get(pc) or {}
    return bool(cle) and bool(e.get("cle_sha")) and secrets.compare_digest(e["cle_sha"], hashlib.sha256(str(cle).encode()).hexdigest())


def _contact(pc, imprimante="", imprimantes=None, version="", session=""):
    ps = postes(); e = ps.setdefault(str(pc).upper(), {})
    e.update(vu=time.time(), vu_txt=datetime.now().strftime("%d/%m %H:%M"), imprimante=str(imprimante)[:80], version=str(version)[:20],
             imprimantes=[str(x)[:80] for x in (imprimantes or [])][:15])
    if session: e.setdefault("sessions", {})[str(session)[:40]] = datetime.now().strftime("%d/%m %H:%M")
    ecrire(POSTES_F, ps)


def _signe(pc, msg):
    """Signe de vie sans cle (diagnostic seulement, aucune donnee) : ou en est le programme d'impression de cet ordinateur."""
    pc = str(pc or "").upper()
    if pc not in POSTES or pc == PAMIERS: return
    ps = postes(); e = ps.setdefault(pc, {})
    e["signe"] = datetime.now().strftime("%d/%m %H:%M") + " " + re.sub(r"[^\w .,:;'()/+-]", "", str(msg))[:160]
    ecrire(POSTES_F, ps)


def resume():
    """Pour /sante : etat des imprimantes (pas de nom de document)."""
    ps = postes(); tr = travaux()
    return {POSTES[pc]: {"vu": (ps.get(pc) or {}).get("vu_txt"), "imprimante": (ps.get(pc) or {}).get("imprimante"), "signe": (ps.get(pc) or {}).get("signe"),
                         "inscrit": bool((ps.get(pc) or {}).get("cle_sha")), "version": (ps.get(pc) or {}).get("version"), "sessions": (ps.get(pc) or {}).get("sessions"),
                         "en_attente": sum(1 for t in tr if t["etat"] == "a_imprimer" and poste_de(t) == pc)} for pc in POSTES if pc != PAMIERS}


def _etat_du_pont(jid, etat, poste=PAMIERS):
    """etat : « IMPRIME … », « ATTENTE … » (reessai plus tard, ex. Brother eteinte) ou un message d'erreur."""
    tr = travaux(); t = next((x for x in tr if x["id"] == jid and poste_de(x) == poste), None)
    if not t: return False
    etat = str(etat or "")[:300]; t["maj"] = time.time()
    if etat.startswith(("IMPRIME", "RANGE")): t["etat"] = "imprime"; t["info"] = etat
    elif etat.startswith("ATTENTE"): t["info"] = etat  # reste a imprimer, le pont reessaiera
    else:
        t["essais"] = t.get("essais", 0) + 1; t["info"] = etat
        if t["essais"] >= 3: t["etat"] = "erreur"
    ecrire(os.path.join(DOSSIER, "travaux.json"), tr); return True


def tache(r, mode, envoyer_mail, pour_ivo, signaler):
    # Une erreur de la boite (coupure Gmail...) ne doit pas envoyer un e-mail toutes les 2 minutes : un seul avertissement
    try: nouveaux, refuses = releve(r); pb = []
    except Exception as x: nouveaux = refuses = 0; pb = [f"La boîte {r.get('gmail_adresse')} n'a pas pu être lue : {str(x)[:150]}"]
    f = os.path.join(DOSSIER, "echecs-boite.json"); n = (lire(f, 0) + 1) if pb else 0; ecrire(f, n)
    signaler("impressions-boite", pb if n >= 5 else [], r, "Imprimante Rocade : boîte mail illisible", "Le Cœur réessaie toutes les 2 minutes.")
    try: __import__("impression_directe").tour()  # 26/12/2026 : sans ordinateur (endormi tant que la liaison n'est pas installee)
    except Exception as x: print("impression directe :", type(x).__name__, x)
    tr = travaux(); change = False
    # Un e-mail de confirmation par lot, quand tout le lot est fini
    for lot in sorted({t["lot"] for t in tr}):
        ts = [t for t in tr if t["lot"] == lot]
        if any(t["etat"] in ("a_imprimer", "envoi_direct") for t in ts) or all(t.get("annonce") for t in ts): continue
        ok = [t for t in ts if t["etat"] == "imprime"]; ko = [t for t in ts if t["etat"] == "erreur"]
        lignes = [f"✅ {t['nom']}" + (f" ({t['copies']} exemplaires)" if t["copies"] > 1 else "") for t in ok] + [f"❌ {t['nom']} : {t['info']}" for t in ko]
        lieu = NOMS.get(ts[0].get("poste") if "poste" in ts[0] else PAMIERS, "imprimante inconnue")
        if ts[0].get("dossier") and ok and not ko:
            sujet = f"✅ Rangé sur le Bureau — {lieu} : {ts[0]['dossier']} ({len(ok)} documents)"
        else: sujet = (f"✅ Imprimé — {lieu}" if not ko else f"⚠️ Impression {lieu} : pas tout imprimé") + f" ({len(ok)} document{'s' if len(ok) > 1 else ''})"
        if ts[0].get("poste") == "": sujet = "⚠️ Impression : je n'ai pas compris sur quelle imprimante"
        try:
            envoyer_mail(r, pour_ivo, sujet, f"Bonjour Ivo,\n\n{'Rangé sur le Bureau' if ts[0].get('dossier') else 'Impression'} — {lieu} :\n\n" + "\n".join(lignes)
                         + ("\n\nPour réessayer, renvoyez l'e-mail avec « IMPRIMANTE ROCADE », « IMPRIMANTE METAIRIE RECEPTION » ou « IMPRIMANTE METAIRIE ETAGE » dans l'objet." if ko else "") + "\n\nLe serveur Projet 2027")
            for t in ts: t["annonce"] = True
            change = True
        except Exception: pass
    if change:
        faits = {t["id"] for t in tr if t.get("annonce")}
        with VERROU:
            tr2 = travaux()
            for t in tr2:
                if t["id"] in faits: t["annonce"] = True
            ecrire(os.path.join(DOSSIER, "travaux.json"), tr2)
    # Controle automatique : un document qui attend trop longtemps
    vieux = [t for t in tr if t["etat"] == "a_imprimer" and time.time() - t["recu"] > ATTENTE_ALERTE]
    ps = postes()
    def pourquoi(t):
        pc = poste_de(t); vu = (ps.get(pc) or {}).get("vu")
        if pc in POSTES and pc != PAMIERS and (not vu or time.time() - vu > 600): return " — l'ordinateur ne répond pas (éteint, en veille ou pas encore équipé)"
        return f" ({t['info']})" if t.get("info") else ""
    signaler("impressions", [f"{NOMS.get(poste_de(t), '?')} : « {t['nom']} » attend depuis {int((time.time() - t['recu']) / 60)} min{pourquoi(t)}" for t in vieux],
             r, "documents pas encore imprimés",
             "Le Cœur réessaie tout seul. Vérifiez que l'ordinateur est allumé (pas en veille) et que l'imprimante a du papier et n'affiche pas d'erreur.")
    # Menage : PDF imprimes gardes 7 jours
    for t in tr:
        if t["etat"] != "a_imprimer" and time.time() - t["recu"] > 7 * 86400:
            try: os.remove(os.path.join(DOSSIER, t["id"] + ".pdf"))
            except Exception: pass
    attente = sum(1 for t in tr if t["etat"] == "a_imprimer")
    return f"{nouveaux} nouveau(x) document(s) reçu(s), {attente} en attente d'impression" + (f", {refuses} e-mail(s) refusé(s) (pas d'Ivo)" if refuses else "")


# 25/12/2026 : versions protegees par le verrou (appelees par app.py)
def inscrire(*a, **k):
    with VERROU: return _inscrire(*a, **k)
def contact(*a, **k):
    with VERROU: return _contact(*a, **k)
def signe(*a, **k):
    with VERROU: return _signe(*a, **k)
def etat_du_pont(*a, **k):
    with VERROU: return _etat_du_pont(*a, **k)


def ajouter_pdf(poste, nom, octets, objet=""):
    """Met un PDF du Coeur lui-meme (ex. demonstration du menu QR) dans la file d'une imprimante."""
    if not octets.startswith(b"%PDF"): return None
    with VERROU:
        os.makedirs(DOSSIER, exist_ok=True); tr = travaux()
        jid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3) + "-1"
        with open(os.path.join(DOSSIER, jid + ".pdf"), "wb") as h: h.write(octets)
        tr.append({"id": jid, "lot": jid[:-2], "nom": nom_propre(nom), "sha": hashlib.sha256(octets).hexdigest(), "copies": 1,
                   "etat": "a_imprimer", "recu": time.time(), "de": "coeur", "objet": objet[:150], "poste": poste, "info": ""})
        ecrire(os.path.join(DOSSIER, "travaux.json"), tr[-500:])
    return jid
