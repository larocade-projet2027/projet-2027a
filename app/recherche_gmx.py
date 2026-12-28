# Projet 2027 - Recherche ponctuelle dans les boites GMX de l'hotel, demandee par Claude (20/12/2026).
# Claude depose app/recherches/gmx.json ({"id", "mots", "pour"}) dans le depot ; le pont de Pamiers (pont-serveur.ps1,
# fonction Gmx-Chercher) fait la recherche avec ses mots de passe (ils ne quittent jamais l'ordinateur), renvoie le
# resultat au Coeur, qui le garde dans /data (jamais dans le depot public) et l'envoie par e-mail a l'adresse "pour".
import email, email.header, email.policy, json, os, re, smtplib, ssl, time
from email.message import EmailMessage

DATA = "/data"
DEMANDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recherches", "gmx.json")
FAITES = os.path.join(DATA, "gmx-recherches.json")
AUTORISES = {"cordes81170@gmail.com", "pic09100@gmail.com", "comptabilite.larocade@gmail.com"}  # boites d'Ivo seulement

DEPART = time.time()  # 28/12/2026 : une recherche commencee avant un redemarrage du Coeur est reprise tout de suite

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.replace(t, f)

def demande():
    """Pour le pont : la recherche a faire (une seule fois par id), ou {}."""
    d = lire(DEMANDE, {})
    if not d.get("id") or not d.get("mots"): return {}
    st = lire(FAITES, {}).get(d["id"], {})
    if st.get("fait"): return {}
    if st.get("donne", 0) > DEPART and time.time() - st["donne"] < 1800: return {}  # deja donnee il y a moins de 30 min
    tout = lire(FAITES, {}); tout.setdefault(d["id"], {})["donne"] = time.time(); ecrire(FAITES, tout)
    return {"id": d["id"], "mots": [m for m in d["mots"] if re.fullmatch(r"[\w@.\-]{3,60}", m)]}

def dec(v):
    out = ""
    for t, enc in email.header.decode_header(v or ""):
        out += t.decode(enc or "utf-8", "replace") if isinstance(t, bytes) else t
    return out

def decouper(brut):
    """Texte du pont -> liste d'e-mails (boite, dossier, en-tetes, texte, pieces jointes)."""
    res, boite = [], ""
    for bloc in re.split(r"\r?\n(?====? ?MAIL |### BOITE )", "\n" + brut):
        if bloc.startswith("### BOITE "):
            boite = bloc.split("\n")[0][10:].split(" : ")[0].split(" / ")[0]; continue
        m = re.match(r"=== MAIL (\S+) DOSSIER ([^\n]*)\n", bloc)
        if not m: continue
        corps = bloc[m.end():]
        lit = re.search(r"\{(\d+)\}\r?\n", corps)
        if not lit: continue
        brut_mail = corps[lit.end():]
        brut_mail = re.split(r"\r?\n\)\r?\n[A-Z]\d+ (?:OK|NO|BAD)", brut_mail)[0]
        try: msg = email.message_from_string(brut_mail, policy=email.policy.default)
        except Exception: continue
        res.append(analyser(msg, boite, m.group(2).strip()))
    return res

def analyser(msg, boite, dossier):
    texte, pj = "", []
    for p in msg.walk():
        if p.is_multipart(): continue
        nom = p.get_filename()
        if nom:
            try: pj.append((dec(nom), p.get_content_type(), p.get_payload(decode=True) or b""))
            except Exception: pj.append((dec(nom), p.get_content_type(), b""))
        elif p.get_content_type() in ("text/plain", "text/html") and len(texte) < 8000:
            try: t = p.get_content()
            except Exception: t = (p.get_payload(decode=True) or b"").decode("utf-8", "replace")
            if p.get_content_type() == "text/html":
                t = re.sub(r"(?is)<(script|style).*?</\1>", "", t); t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", t)
                t = re.sub(r"<[^>]+>", " ", t); t = re.sub(r"&nbsp;", " ", t); t = re.sub(r"[ \t]+", " ", t)
            if not texte or p.get_content_type() == "text/plain": texte = re.sub(r"\n\s*\n+", "\n\n", t).strip()
    return {"boite": boite, "dossier": dossier, "de": dec(msg.get("From", "")), "a": dec(msg.get("To", "")),
            "date": msg.get("Date", ""), "objet": dec(msg.get("Subject", "")), "texte": texte[:8000], "pj": pj}

def faire_direct(r):
    """26/12/2026 : le Coeur fait lui-meme la recherche demandee (gmx.py), sans l'ordinateur de Pamiers."""
    import gmx
    d = demande()
    if not d: return ""
    mails = gmx.chercher(r, d["mots"]); dem = lire(DEMANDE, {})
    if dem.get("id") != d["id"]: return ""
    try: envoyer(r, dem, d["id"], "", mails=mails)
    except Exception as e:
        noter(d["id"], erreur_coeur=f"{type(e).__name__}: {e}"[:300], erreur_quand=time.time())
        envoyer(r, dem, d["id"], "", sans_pj=True, mails=mails)
    return f"recherche faite par le Cœur : {len(mails)} e-mail(s)"

def noter(i, **v):
    tout = lire(FAITES, {}); tout.setdefault(i, {}).update(v); ecrire(FAITES, tout)

def recevoir(r, f):
    """Le pont renvoie le resultat (ou son erreur) : garde-le et envoie-le par e-mail. Ne plante jamais."""
    d = lire(DEMANDE, {}); i = str(f.get("id", ""))[:80]
    if not i or i != d.get("id"): return {"ok": False, "erreur": "id inconnu"}
    if f.get("erreur"):
        noter(i, erreur_pont=str(f["erreur"])[:300], erreur_quand=time.time()); return {"ok": True}
    try: return envoyer(r, d, i, str(f.get("texte", "")))
    except Exception as e:
        noter(i, erreur_coeur=f"{type(e).__name__}: {e}"[:300], erreur_quand=time.time())
        try: return envoyer(r, d, i, str(f.get("texte", "")), sans_pj=True)
        except Exception as e2:
            noter(i, erreur_coeur2=f"{type(e2).__name__}: {e2}"[:300]); return {"ok": False, "erreur": str(e2)[:200]}

def envoyer(r, d, i, brut, sans_pj=False, mails=None):
    if mails is None:
        with open(os.path.join(DATA, "gmx-resultat-" + re.sub(r"[^\w\-]", "_", i) + ".txt"), "w") as h: h.write(brut)
        mails = decouper(brut)
    pour = d.get("pour") if d.get("pour") in AUTORISES else "cordes81170@gmail.com"
    m = EmailMessage(); m["Subject"] = f"Recherche GMX ({', '.join(d.get('mots', []))}) : {len(mails)} e-mail(s) trouvé(s)"
    m["From"] = f"Projet 2027 <{r['gmail_adresse']}>"; m["To"] = pour
    lignes = [f"Recherche dans les boîtes GMX de l'hôtel : {', '.join(d.get('mots', []))}", f"{len(mails)} e-mail(s) trouvé(s).", ""]
    taille = 0; jointes = []
    if sans_pj: lignes.append("(Pièces jointes retirées : trop lourdes ou illisibles. Le texte brut est gardé sur le serveur.)")
    for k, x in enumerate(mails[:80], 1):
        lignes += [f"===== {k}. {x['objet']}", f"Boîte : {x['boite']} / {x['dossier']}", f"De : {x['de']}", f"À : {x['a']}", f"Date : {x['date']}",
                   "Pièces jointes : " + (", ".join(n for n, _, _ in x["pj"]) or "aucune"), "", x["texte"], ""]
        for n, t, b in x["pj"]:
            if not sans_pj and b and taille + len(b) < 12_000_000 and (t == "application/pdf" or n.lower().endswith((".pdf", ".jpg", ".jpeg", ".png"))):
                ma, _, mi = (t if "/" in t else "application/octet-stream").partition("/")
                jointes.append((b, ma, mi, f"{k}-{n}"[:120])); taille += len(b)
    try: rates = (__import__("gmx").lire(__import__("gmx").ETAT, {}).get("recherche") or {}).get("rates", 0) if not brut else 0
    except Exception: rates = 0
    if rates: lignes.insert(2, f"ATTENTION : {rates} dossier(s) ou e-mail(s) pas lus, la recherche n'est pas complète.")
    if not mails: lignes.append("Rien trouvé. (Le texte brut est gardé sur le serveur.)")
    m.set_content("\n".join(lignes)[:400000])
    for b, ma, mi, n in jointes: m.add_attachment(b, maintype=ma, subtype=mi, filename=n)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60) as s:
        s.login(r["gmail_adresse"], r["gmail_code"]); s.send_message(m)
    noter(i, fait=time.time(), trouves=len(mails), pour=pour, sans_pj=sans_pj)
    return {"ok": True, "trouves": len(mails)}

def etat():
    d = lire(DEMANDE, {}); return {"id": d.get("id"), **lire(FAITES, {}).get(d.get("id", ""), {})}
