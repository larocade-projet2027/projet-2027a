# Projet 2027 - « Imprimante Rocade » (19/12/2026, demande d'Ivo)
# Pour imprimer un document sur la Brother de La Rocade (Pamiers), il suffit d'envoyer un e-mail :
#   - a : comptabilite.larocade@gmail.com (la boite que le Coeur lit)
#   - objet : contient « IMPRIMANTE ROCADE »
#   - pieces jointes : les PDF a imprimer (une fois chacun ; « 2 exemplaires » dans l'objet ou le texte = 2 fois, 5 maximum)
# Seules les boites d'Ivo sont acceptees (adresse Gmail verifiee par Google : DMARC « pass »), sinon rien n'est imprime.
# Le Coeur garde les PDF dans /data/impressions (JAMAIS dans le depot public : fiches de paye, etc.),
# le pont de Pamiers (app/bras/pont-serveur.ps1) les telecharge, les imprime sur la Brother et rend le resultat.
# Ivo recoit un e-mail « ✅ imprime » ; si l'impression traine ou echoue, il est prevenu (controle automatique).
import email, email.header, email.utils, hashlib, imaplib, json, os, re, time, unicodedata
from datetime import date, datetime, timedelta

DOSSIER = "/data/impressions"
VUS = os.path.join(DOSSIER, "emails-vus.json")
MOT_CLE = "IMPRIMANTE ROCADE"
EXPEDITEURS = {"pic09100@gmail.com", "cordes81170@gmail.com", "81170cordes@gmail.com", "hotellarocade@gmail.com",
               "comptabilite.larocade@gmail.com", "75sopea@gmail.com", "maseho81170@gmail.com"}
MAX_PDF = 20                 # par e-mail
MAX_OCTETS = 15 * 1024 * 1024
ATTENTE_ALERTE = 15 * 60     # secondes : au-dela, Ivo est prevenu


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


def nombre_copies(texte):
    m = re.search(r"\b([1-5])\s*(?:x\b|fois\b|exemplaires?\b|copies?\b)", sans_accents(texte or "").lower())
    return int(m.group(1)) if m else 1


def travaux(): return lire(os.path.join(DOSSIER, "travaux.json"), [])


def releve(r):
    """Lit la boite du Coeur, garde les PDF des e-mails « IMPRIMANTE ROCADE » d'Ivo. Renvoie un petit resume."""
    os.makedirs(DOSSIER, exist_ok=True)
    vus = lire(VUS, []); tr = travaux(); nouveaux = refuses = 0
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")
        M.select(tous, readonly=True)
        depuis = (date.today() - timedelta(days=2)).strftime("%d-%b-%Y")
        typ, ids = M.search(None, f'(SINCE {depuis} SUBJECT "{MOT_CLE}")')
        for i in (ids[0].split() if ids and ids[0] else []):
            typ, d = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
            mid = email.message_from_bytes(d[0][1]).get("Message-ID", "").strip() or f"sans-id-{i.decode()}"
            if mid in vus: continue
            typ, d = M.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(d[0][1]); vus.append(mid)
            objet = dec(msg.get("Subject"))
            if MOT_CLE not in sans_accents(objet).upper(): continue
            de = expediteur_sur(msg)
            if not de: refuses += 1; continue
            texte = ""
            for p in msg.walk():
                if p.get_content_type() == "text/plain" and not p.get_filename():
                    try: texte += p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
                    except Exception: pass
            copies = nombre_copies(objet + " " + texte[:500])
            lot = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(mid.encode()).hexdigest()[:6]
            n = 0
            for p in msg.walk():
                fn = dec(p.get_filename() or "")
                if not fn or not (fn.lower().endswith(".pdf") or p.get_content_type() == "application/pdf"): continue
                b = p.get_payload(decode=True) or b""
                if not b.startswith(b"%PDF") or len(b) > MAX_OCTETS or n >= MAX_PDF: continue
                n += 1; jid = f"{lot}-{n}"
                with open(os.path.join(DOSSIER, jid + ".pdf"), "wb") as h: h.write(b)
                tr.append({"id": jid, "lot": lot, "nom": nom_propre(fn), "sha": hashlib.sha256(b).hexdigest(), "copies": copies,
                           "etat": "a_imprimer", "recu": time.time(), "de": de, "objet": objet[:150], "info": ""})
            if n == 0:
                tr.append({"id": f"{lot}-0", "lot": lot, "nom": "(aucun PDF)", "sha": "", "copies": 0, "etat": "erreur", "recu": time.time(),
                           "de": de, "objet": objet[:150], "info": "Aucun PDF en pièce jointe dans l'e-mail", "prevenu": False})
            nouveaux += n
    ecrire(VUS, vus[-2000:]); ecrire(os.path.join(DOSSIER, "travaux.json"), tr[-500:])
    return nouveaux, refuses


def pour_pont():
    return [{k: t[k] for k in ("id", "nom", "sha", "copies")} for t in travaux() if t["etat"] == "a_imprimer"]


def pdf(jid):
    if not re.fullmatch(r"[\w\-]+", jid or ""): return None
    t = next((x for x in travaux() if x["id"] == jid and x["etat"] == "a_imprimer"), None)
    if not t: return None
    try:
        with open(os.path.join(DOSSIER, jid + ".pdf"), "rb") as h: return h.read()
    except Exception: return None


def etat_du_pont(jid, etat):
    """etat : « IMPRIME … », « ATTENTE … » (reessai plus tard, ex. Brother eteinte) ou un message d'erreur."""
    tr = travaux(); t = next((x for x in tr if x["id"] == jid), None)
    if not t: return False
    etat = str(etat or "")[:300]; t["maj"] = time.time()
    if etat.startswith("IMPRIME"): t["etat"] = "imprime"; t["info"] = etat
    elif etat.startswith("ATTENTE"): t["info"] = etat  # reste a imprimer, le pont reessaiera
    else:
        t["essais"] = t.get("essais", 0) + 1; t["info"] = etat
        if t["essais"] >= 3: t["etat"] = "erreur"; t["prevenu"] = False
    ecrire(os.path.join(DOSSIER, "travaux.json"), tr); return True


def tache(r, mode, envoyer_mail, pour_ivo, signaler):
    # Une erreur de la boite (coupure Gmail...) ne doit pas envoyer un e-mail toutes les 2 minutes : un seul avertissement
    try: nouveaux, refuses = releve(r); pb = []
    except Exception as x: nouveaux = refuses = 0; pb = [f"La boîte {r.get('gmail_adresse')} n'a pas pu être lue : {str(x)[:150]}"]
    f = os.path.join(DOSSIER, "echecs-boite.json"); n = (lire(f, 0) + 1) if pb else 0; ecrire(f, n)
    signaler("impressions-boite", pb if n >= 5 else [], r, "Imprimante Rocade : boîte mail illisible", "Le Cœur réessaie toutes les 2 minutes.")
    tr = travaux(); change = False
    # Un e-mail de confirmation par lot, quand tout le lot est fini
    for lot in sorted({t["lot"] for t in tr}):
        ts = [t for t in tr if t["lot"] == lot]
        if any(t["etat"] == "a_imprimer" for t in ts) or all(t.get("annonce") for t in ts): continue
        ok = [t for t in ts if t["etat"] == "imprime"]; ko = [t for t in ts if t["etat"] == "erreur"]
        lignes = [f"✅ {t['nom']}" + (f" ({t['copies']} exemplaires)" if t["copies"] > 1 else "") for t in ok] + [f"❌ {t['nom']} : {t['info']}" for t in ko]
        sujet = ("✅ Imprimé à La Rocade" if not ko else "⚠️ Imprimante Rocade : pas tout imprimé") + f" ({len(ok)} document{'s' if len(ok) > 1 else ''})"
        try:
            envoyer_mail(r, pour_ivo, sujet, "Bonjour Ivo,\n\nImpression sur la Brother de La Rocade (Pamiers) :\n\n" + "\n".join(lignes)
                         + ("\n\nPour réessayer, renvoyez l'e-mail avec « IMPRIMANTE ROCADE » dans l'objet." if ko else "") + "\n\nLe serveur Projet 2027")
            for t in ts: t["annonce"] = True
            change = True
        except Exception: pass
    if change: ecrire(os.path.join(DOSSIER, "travaux.json"), tr)
    # Controle automatique : un document qui attend trop longtemps
    vieux = [t for t in tr if t["etat"] == "a_imprimer" and time.time() - t["recu"] > ATTENTE_ALERTE]
    signaler("impressions", [f"« {t['nom']} » attend depuis {int((time.time() - t['recu']) / 60)} min" + (f" ({t['info']})" if t.get("info") else "") for t in vieux],
             r, "documents pas encore imprimés à La Rocade",
             "Le Cœur réessaie tout seul. Vérifiez que l'ordinateur de La Rocade est allumé et que la Brother a du papier et n'affiche pas d'erreur.")
    # Menage : PDF imprimes gardes 7 jours
    for t in tr:
        if t["etat"] != "a_imprimer" and time.time() - t["recu"] > 7 * 86400:
            try: os.remove(os.path.join(DOSSIER, t["id"] + ".pdf"))
            except Exception: pass
    attente = sum(1 for t in tr if t["etat"] == "a_imprimer")
    return f"{nouveaux} nouveau(x) document(s) reçu(s), {attente} en attente d'impression" + (f", {refuses} e-mail(s) refusé(s) (pas d'Ivo)" if refuses else "")
