# Projet 2027 - Recuperer un fichier de l'ordinateur de Pamiers, demande par Claude (21/12/2026).
# Claude depose app/recherches/fichier.json ({"id", "chemin", "pour"}) ; chemin relatif au dossier de l'utilisateur
# (ex. "Documents\\Comptabilite PIC 09 2026\\....xlsx"). Le pont de Pamiers (fonction Fichier-Envoyer) l'envoie au Coeur,
# qui le garde dans /data/fichiers (jamais dans le depot public) et l'envoie par e-mail a une boite d'Ivo. Une fois par id.
import base64, json, os, re, smtplib, ssl, time
from email.message import EmailMessage

DATA = "/data"
DEMANDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recherches", "fichier.json")
FAITES = os.path.join(DATA, "fichiers-demandes.json")
DOSSIER = os.path.join(DATA, "fichiers")
AUTORISES = {"cordes81170@gmail.com", "pic09100@gmail.com", "comptabilite.larocade@gmail.com"}
EXT = (".xlsx", ".xls", ".csv", ".pdf", ".docx", ".txt")

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.replace(t, f)

def noter(i, **v):
    tout = lire(FAITES, {}); tout.setdefault(i, {}).update(v); ecrire(FAITES, tout)

def chemin_ok(c):
    c = str(c or "").replace("/", "\\")
    return c if (c.lower().endswith(EXT) and ".." not in c and not re.match(r"^[a-zA-Z]:|^\\", c) and len(c) < 300) else ""

def demande():
    """Pour le pont : le fichier a envoyer (une fois par id), ou {}."""
    d = lire(DEMANDE, {})
    c = chemin_ok(d.get("chemin"))
    if not d.get("id") or not c: return {}
    st = lire(FAITES, {}).get(d["id"], {})
    if st.get("fait"): return {}
    if st.get("donne") and time.time() - st["donne"] < 1800: return {}
    noter(d["id"], donne=time.time())
    return {"id": d["id"], "chemin": c}

def recevoir(r, f):
    d = lire(DEMANDE, {}); i = str(f.get("id", ""))[:80]
    if not i or i != d.get("id"): return {"ok": False, "erreur": "id inconnu"}
    if f.get("erreur"):
        noter(i, erreur_pont=str(f["erreur"])[:300], erreur_quand=time.time())
        envoyer(r, d, i, None, None, str(f["erreur"])[:300]); return {"ok": True}
    try:
        b = base64.b64decode(f.get("contenu", ""))
        nom = re.sub(r"[^\w\-. ()]", "_", os.path.basename(chemin_ok(d.get("chemin")).replace("\\", "/")))[:150] or "fichier"
        os.makedirs(DOSSIER, exist_ok=True)
        with open(os.path.join(DOSSIER, nom), "wb") as h: h.write(b)
        return envoyer(r, d, i, nom, b, None)
    except Exception as e:
        noter(i, erreur_coeur=f"{type(e).__name__}: {e}"[:300]); return {"ok": False, "erreur": str(e)[:200]}

def envoyer(r, d, i, nom, b, erreur):
    pour = d.get("pour") if d.get("pour") in AUTORISES else "cordes81170@gmail.com"
    m = EmailMessage(); m["From"] = f"Projet 2027 <{r['gmail_adresse']}>"; m["To"] = pour
    if erreur:
        m["Subject"] = f"Fichier de Pamiers NON récupéré ({i})"
        m.set_content(f"Le fichier demandé n'a pas pu être lu sur l'ordinateur de Pamiers.\nChemin : {d.get('chemin')}\nErreur : {erreur}")
    else:
        m["Subject"] = f"Fichier de Pamiers : {nom}"
        m.set_content(f"Fichier récupéré sur l'ordinateur de Pamiers ({len(b)} octets).\nChemin : {d.get('chemin')}\nDemande : {i}")
        m.add_attachment(b, maintype="application", subtype="octet-stream", filename=nom)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60) as s:
        s.login(r["gmail_adresse"], r["gmail_code"]); s.send_message(m)
    if not erreur: noter(i, fait=time.time(), nom=nom, octets=len(b), pour=pour)
    return {"ok": True}

def etat():
    d = lire(DEMANDE, {}); return {"id": d.get("id"), **lire(FAITES, {}).get(d.get("id", ""), {})}
