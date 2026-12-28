# Projet 2027 - Reservations dictees par Ivo a Claude (Ivo, 28/12/2026 : « tu me fais une reservation pour la chambre … »).
# Le nom du client ne va JAMAIS dans ce depot public : Claude envoie un e-mail prive au Coeur (meme chemin que « CODE PORTE »),
# objet « RESERVATION ROCADE », texte :
#   nom: ...              (obligatoire ; nom de famille ou societe)
#   prenom: ...           (ou « Société »)
#   chambre: 148          (celle dite par Ivo ; sans cette ligne, le Coeur choisit)
#   arrivee: AAAA-MM-JJ
#   depart: AAAA-MM-JJ
#   personnes: 1
#   soiree etape: oui     (prix calcule ici)   ou   prix: 249   (total du sejour)
#   note: ...             (facultatif, ajoute au commentaire)
# Lu toutes les 2 minutes (tache « resaivo ») ; le robot Chrome (extension 3.16 ou plus) cree la reservation dans Amenitiz, une seule fois.
# Donnees dans /data/resa-ivo ; etat sans donnee client : /sante -> resa_ivo.
import email, hashlib, imaplib, json, os, re
from datetime import date, datetime, timedelta

DATA = "/data/resa-ivo"
CHAMBRES = {101, 102, 103, 104, 105, 106, *range(139, 152), 153, 154, 155, 156, 157, *range(161, 168)}

def lire(f, d):
    try:
        with open(os.path.join(DATA, f)) as h: return json.load(h)
    except Exception: return d
def ecrire(f, v):
    os.makedirs(DATA, exist_ok=True); p = os.path.join(DATA, f)
    with open(p + ".tmp", "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)

def analyser(texte, auj=None):
    """Texte recu -> travail pour le robot. ValueError (en francais) si quelque chose manque : jamais rien de devine."""
    from chambres import _n
    auj = auj or date.today(); c = {}
    for l in texte.splitlines():
        m = re.match(r"\s*([^:]{2,20}?)\s*:\s*(.+?)\s*$", l)
        if m: c.setdefault(_n(m[1]).strip(), m[2])
    if not c.get("nom"): raise ValueError("le nom manque")
    try: du, au = date.fromisoformat(c["arrivee"]), date.fromisoformat(c["depart"])
    except (KeyError, ValueError): raise ValueError("les dates manquent ou sont mal écrites")
    if not auj <= du < au <= du + timedelta(days=92): raise ValueError("les dates ne sont pas possibles (arrivée passée, ou départ avant l'arrivée)")
    ch = None
    if c.get("chambre"):
        if not c["chambre"].isdigit() or int(c["chambre"]) not in CHAMBRES: raise ValueError("cette chambre n'existe pas")
        ch = int(c["chambre"])
    if not re.fullmatch(r"[1-6]", c.get("personnes", "1")): raise ValueError("le nombre de personnes n'est pas possible")
    pers = int(c.get("personnes", "1")); nuits = (au - du).days
    se = _n(c.get("soiree etape", "")).startswith("oui"); prix = None
    if se: prix = round(nuits * ((104.90 if du >= date(2027, 1, 1) else 103.90) + 40 * (pers - 1)), 2)
    elif c.get("prix"):
        try: prix = float(c["prix"].replace("€", "").replace(",", ".").strip())
        except ValueError: raise ValueError("le prix est mal écrit")
    nom, prenom = c["nom"][:80], c.get("prenom", "")[:40]
    com = " // ".join(x for x in ("Soirée étape" if se else "", f"{prenom} {nom}".strip(), f"{pers} pers.", c.get("note", "")[:200]) if x)
    return {"type": "creer", "organisme": "IVO", "nom": nom, "prenom": prenom, "arrivee": du.isoformat(), "depart": au.isoformat(), "nuits": nuits,
            "adultes": pers, "enfants": 0, "personnes": pers, "chambre": ch, "chambre_fixe": bool(ch), "prix": prix, "commentaire": com, "se": se}

def choisir(t):
    """Numero au debut du commentaire ; « conflit » : la chambre dite par Ivo est deja notee pour quelqu'un sur notre page."""
    import pec as P
    du, au = date.fromisoformat(t["arrivee"]), date.fromisoformat(t["depart"])
    if t["chambre"]: t["conflit"] = any(n == t["chambre"] and du < b and a < au for n, a, b in P.occupation())
    else: t["chambre"] = P.chambre_libre([], [], du, au, t["personnes"])
    t["commentaire"] = f"{t['chambre'] or '?'} OK // " + t["commentaire"]
    return t

def releve(r):
    import impressions as I
    vus = lire("vus.json", []); n0 = len(vus); l = lire("resas.json", {}); alertes = []; quand = datetime.now().strftime("%d/%m/%Y %H:%M")
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
        M.login(r["gmail_adresse"], r["gmail_code"])
        M.select(next((q.decode().split(' "/" ')[-1] for q in M.list()[1] if b"\\All" in q), "INBOX"), readonly=True)
        ids = M.search(None, f'(SINCE {(date.today() - timedelta(days=1)).strftime("%d-%b-%Y")} SUBJECT "RESERVATION ROCADE")')[1]
        for i in (ids[0].split() if ids and ids[0] else []):
            msg = email.message_from_bytes(M.fetch(i, "(BODY.PEEK[])")[1][0][1]); mid = msg.get("Message-ID", "").strip()
            if not mid or mid in vus: continue
            vus.append(mid)
            if not I.expediteur_sur(msg): continue
            t = "\n".join(q.get_payload(decode=True).decode(q.get_content_charset() or "utf-8", "replace") for q in msg.walk() if q.get_content_type() == "text/plain")
            cle = "ivo-" + hashlib.sha1(mid.encode()).hexdigest()[:12]
            try: l[cle] = dict(choisir(analyser(t)), cle=cle, recu=quand)
            except Exception as e:
                l[cle] = {"cle": cle, "erreur": str(e)[:150], "recu": quand}
                alertes.append(f"⚠️ Une réservation demandée n'a pas pu être lue : {str(e)[:150]}. Rien n'a été créé.")
    if len(vus) != n0: ecrire("resas.json", dict(list(l.items())[-300:])); ecrire("vus.json", vus[-300:])
    return alertes

def jobs():
    """Travaux pour /api/amz/jobs2 (seulement l'extension 3.16 ou plus : l'ancienne ecrirait « 115 » apres le nom)."""
    return [{k: v for k, v in x.items() if k not in ("recu", "se", "dit", "conflit")} for x in lire("resas.json", {}).values()
            if not x.get("erreur") and x["depart"] > date.today().isoformat()]

def suivre(maint=None):
    """Ivo prevenu une fois : creee, ou pas reussie apres 3 essais, ou toujours rien au bout de 40 minutes."""
    import pec as P
    maint = maint or datetime.now(); robot = P.lire(P.chemin("robot.json"), {}); l = lire("resas.json", {}); al = []; fr = lambda j: f"{j[8:]}/{j[5:7]}"
    for k, x in l.items():
        if x.get("erreur"): continue
        z = robot.get(k) or {}; info = str(z.get("info", ""))[:120]
        qui = f"{x['prenom']} {x['nom']}".strip() + f", chambre {x['chambre'] or '?'}, du {fr(x['arrivee'])} au {fr(x['depart'])}"
        if z.get("ok"):
            if x.get("dit") != "ok":
                x["dit"] = "ok"
                al.append(f"✅ Réservation faite dans Amenitiz : {qui} ({info})." + (f" Attention : la {x['chambre']} était déjà notée pour quelqu'un d'autre sur la page Accueil." if x.get("conflit") else ""))
        elif z.get("essais", 0) >= 3:
            if x.get("dit") != "echec": x["dit"] = "echec"; al.append(f"⚠️ Réservation PAS faite : {qui} ({info}). À mettre dans Amenitiz à la main.")
        elif not x.get("dit") and maint - datetime.strptime(x["recu"], "%d/%m/%Y %H:%M") > timedelta(minutes=40):
            x["dit"] = "attente"; al.append(f"⏳ Réservation toujours pas faite après 40 minutes : {qui}. Vérifiez que Chrome est ouvert et connecté à Amenitiz sur un ordinateur. Le Cœur continue d'essayer.")
    if al: ecrire("resas.json", l)
    return al

def tache(r, mode, envoyer_mail, pour_ivo):
    try: al = releve(r)
    except Exception as e: return f"⚠️ La boîte n'a pas répondu ({type(e).__name__}) : nouvel essai dans 2 minutes"   # code Gmail refuse : la tache « cles » previent Ivo
    al += suivre()
    if al: envoyer_mail(r, pour_ivo, "Projet 2027 : réservation demandée", "Bonjour Ivo,\n\n" + "\n\n".join(al) + "\n\nLe Cœur")
    return f"✅ {len(al)} message(s) à Ivo"

def etat():
    """Pour /sante : aucune donnee client."""
    try:
        import pec as P
        robot = P.lire(P.chemin("robot.json"), {})
        return [dict({q: x.get(q) for q in ("recu", "chambre", "arrivee", "depart", "se", "prix", "conflit", "erreur", "dit")},
                     robot={q: (robot.get(k) or {}).get(q) for q in ("ok", "info", "quand", "essais")}) for k, x in list(lire("resas.json", {}).items())[-5:]]
    except Exception as e: return str(e)[:80]
