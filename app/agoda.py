# Projet 2027 - Reservations Agoda -> Amenitiz (demande d'Ivo, 20/12/2026).
# Tant qu'Agoda n'est pas branche sur Amenitiz (channel manager), chaque e-mail de reservation Agoda est lu par le Coeur
# et la reservation est creee AUTOMATIQUEMENT dans Amenitiz par le robot de l'extension Chrome de Pamiers
# (meme chemin que les reservations 115 : /api/amz/jobs2, une creation a la fois, jamais de doublon).
#  - CONFIRMATION (La Rocade) : reservation creee, chambre choisie par le Coeur selon le nombre de personnes,
#    commentaire « <chambre> OK // AGODA <n°> // ... // payé Agoda (prépayé) » (chambre deja payee par Agoda : pas de facture de chambre,
#    seulement la taxe de sejour ; le SMS du code part, car « payé » est dans le commentaire).
#  - ANNULATION / MODIFICATION, ou e-mail illisible, ou La Metairie : Ivo est prevenu tout de suite (a faire a la main).
# Les donnees des clients restent sur le serveur (/data/agoda), jamais dans ce depot public.
import email, email.header, imaplib, json, os, re, time
from datetime import date, datetime, timedelta
from html import unescape

DATA = "/data/agoda"
MOIS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

def chemin(*p): return os.path.join(DATA, *p)
def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d
def ecrire(f, v):
    os.makedirs(os.path.dirname(f), exist_ok=True); t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)

# ---------------- Lecture d'un e-mail Agoda ----------------
def html_en_texte(h):
    h = re.sub(r"(?is)<(style|script|head).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|table|h\d|li)>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", "\t", h)
    t = unescape(re.sub(r"<[^>]+>", "", h)).replace("\xa0", " ")
    t = re.sub(r"[ \r]+", " ", t)
    return "\n".join(l.strip(" ") for l in t.split("\n") if l.strip(" \t"))

def texte_mail(msg):
    plain, html_ = "", ""
    for part in msg.walk():
        ct = part.get_content_type()
        if ct in ("text/plain", "text/html") and not part.get_filename():
            t = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
            if ct == "text/html" and not html_: html_ = html_en_texte(t)
            elif ct == "text/plain" and not plain: plain = t
    # le HTML d'Agoda est plus complet (tableaux) ; le texte brut sert de secours
    return html_ if len(html_) > len(plain) // 2 else plain

def _date(t):
    """« 27-Dec-2026 (27-12-2026) » ou « 27-12-2026 » -> date"""
    m = re.search(r"\((\d{2})-(\d{2})-(\d{4})\)", t) or re.search(r"\b(\d{2})-(\d{2})-(\d{4})\b", t)
    if m: return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.search(r"\b(\d{1,2})-([A-Za-z]{3})-(\d{4})\b", t)
    if m and m.group(2).lower() in MOIS: return date(int(m.group(3)), MOIS[m.group(2).lower()], int(m.group(1)))
    return None

def _champ(texte, *etiquettes):
    for e in etiquettes:
        # valeur sur la meme ligne (apres une tabulation) ou sur la ligne suivante (e-mail Agoda en <div>, vu le 20/12/2026)
        m = re.search(e + r"[ \t:]*[\t\n][ \t]*([^\t\n]+)", texte, re.I)
        if m and m.group(1).strip(): return m.group(1).strip()
    return ""

def _eur(t):
    try: return float(t.replace(",", "."))
    except Exception: return None

def analyser(objet, texte):
    """Retourne les informations utiles d'un e-mail de reservation Agoda (ou None si ce n'en est pas un)."""
    m = re.search(r"Agoda\s+(\d{6,})\s*-\s*([A-Za-zÉÈéèû ]+?)(?:\s+H[ôo]tel|\s*:|$)", objet or "")
    num = m.group(1) if m else (re.search(r"Num[ée]ro de r[ée]servation\s*\n?\s*(\d{6,})", texte) or [None, None])[1]
    if not num: return None
    genre = (m.group(2) if m else "").strip().upper()
    if not genre:
        genre = "ANNULATION" if re.search(r"annul|cancel", objet or "", re.I) else "MODIFICATION" if re.search(r"modif|amend", objet or "", re.I) else "CONFIRMATION"
    if re.search(r"ANNUL|CANCEL", genre): genre = "ANNULATION"
    elif re.search(r"MODIF|AMEND|CHANG", genre): genre = "MODIFICATION"
    elif re.search(r"CONFIRM", genre): genre = "CONFIRMATION"
    hotel = "metairie" if re.search(r"M[ée]tairie", texte, re.I) else "rocade" if re.search(r"Rocade", texte, re.I) else ""
    prenom = _champ(texte, r"Pr[ée]nom du client", r"Customer First Name")
    nom = _champ(texte, r"(?<!Pr[ée])(?<!Pre)Nom du client", r"Customer Last Name")
    arr = _date(_champ(texte, r"Enregistrement", r"Check-in"))
    dep = _date(_champ(texte, r"Check-out\s+D[ée]part", r"D[ée]part", r"Check-out"))
    # ligne de la chambre : « Superior Queen Room <tab> 1 <tab> 2 Adults <tab> 0 »
    lc = re.search(r"\n([^\n\t]{3,60}?)\s*\t\s*(\d+)\s*\t\s*(\d+)\s*Adults?(?:[^\n\t]*?(\d+)\s*Child)?", texte, re.I)
    if not lc: lc = re.search(r"\n([^\n]{3,60}?)\s+(\d+)\s+(\d+)\s*Adults?(?:[^\n]*?(\d+)\s*Child)?", texte, re.I)
    type_ch = lc.group(1).strip() if lc else ""
    nb_ch = int(lc.group(2)) if lc else 1
    adultes = int(lc.group(3)) if lc else 0
    enfants = int(lc.group(4)) if lc and lc.group(4) else 0
    pv = re.search(r"Tarif de vente de r[ée]f[ée]rence[^\n]*?\n?[^\n]*?EUR\s*([\d.,]+)", texte, re.I) or re.search(r"Reference sell rate[^\n]*?\n?[^\n]*?EUR\s*([\d.,]+)", texte, re.I)
    pn = re.search(r"Tarif net[^\n]*?\n?[^\n]*?EUR\s*([\d.,]+)", texte, re.I) or re.search(r"Net rate[^\n]*?\n?[^\n]*?EUR\s*([\d.,]+)", texte, re.I)
    return {"num": num, "genre": genre, "hotel": hotel, "prenom": prenom[:40], "nom": nom[:60],
            "arrivee": arr.isoformat() if arr else "", "depart": dep.isoformat() if dep else "",
            "type": type_ch[:60], "nb_chambres": nb_ch, "adultes": adultes, "enfants": enfants,
            "prix": _eur(pv.group(1)) if pv else None, "net": _eur(pn.group(1)) if pn else None,
            "prepaye": bool(re.search(r"PR[ÉE]PAY|PREPAID|payable par\s*\n?\s*Agoda|Payable by\s*\n?\s*Agoda", texte, re.I))}

def lire_mails(boites, jours=12):
    """E-mails d'Agoda des derniers jours, dans toutes les boites Gmail connues du Coeur (lecture seule)."""
    out, err = [], []
    depuis = (date.today() - timedelta(days=jours)).strftime("%d-%b-%Y")
    for adresse, code in boites:
        if not adresse.endswith(("@gmail.com", "@googlemail.com")): continue
        try:
            with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as M:
                M.login(adresse, code)
                tous = next((l.decode().split(' "/" ')[-1] for l in M.list()[1] if b"\\All" in l), "INBOX")
                M.select(tous, readonly=True)
                typ, ids = M.search(None, f'(SINCE {depuis} FROM "agoda")')
                for i in (ids[0].split() if ids and ids[0] else [])[-80:]:
                    typ, d = M.fetch(i, "(BODY.PEEK[])")
                    msg = email.message_from_bytes(d[0][1])
                    objet = "".join(t.decode(e or "utf-8", "replace") if isinstance(t, bytes) else t for t, e in email.header.decode_header(msg.get("Subject") or ""))
                    if not re.search(r"r[ée]servation|booking", objet, re.I): continue
                    out.append({"id": msg.get("Message-ID", "") or f"{adresse}-{i.decode()}", "boite": adresse, "objet": objet[:200],
                                "date": (msg.get("Date") or "")[:31], "texte": texte_mail(msg)[:20000]})
        except Exception as x: err.append(f"{adresse} : {str(x)[:80]}")
    return out, err

# ---------------- Travaux pour le robot Amenitiz (/api/amz/jobs2) ----------------
def jobs():
    """Reservations Agoda a creer dans Amenitiz (meme forme que les creations 115 de pec.py)."""
    return lire(chemin("a-creer.json"), [])

def tache(r, mode, boites, envoyer_mail, pour, signaler):
    import pec as P
    st = lire(chemin("etat.json"), {"vus": [], "resas": {}, "annonces": []})
    # 20/12/2026 : 1re version ne lisait pas les e-mails Agoda en <div> -> on relit tout une fois (lecture v2)
    if not st.get("lecture_v2"): st["vus"] = []; st["lecture_v2"] = True
    vus = set(st.get("vus", [])); resas = st.get("resas", {}); annonces = set(st.get("annonces", []))
    mails, err = lire_mails(boites)
    nouveaux, alertes = 0, []
    for e in sorted(mails, key=lambda x: x["date"]):
        if e["id"] in vus: continue
        vus.add(e["id"])
        a = analyser(e["objet"], e["texte"])
        if not a: continue
        nouveaux += 1
        a["recu"] = datetime.now().strftime("%d/%m/%Y %H:%M"); a["objet"] = e["objet"][:120]
        ancien = resas.get(a["num"])
        resas[a["num"]] = dict(ancien or {}, **a, historique=(ancien or {}).get("historique", []) + [a["genre"]])
        qui = f"{a['prenom']} {a['nom']}".strip() or "client ?"
        sejour = f"{_fr(a['arrivee'])} → {_fr(a['depart'])}"
        if a["genre"] == "ANNULATION":
            alertes.append(f"❌ Agoda n° {a['num']} ANNULÉE ({qui}, {sejour}) : annulez-la aussi dans Amenitiz" +
                           (" (elle y avait été créée automatiquement)." if (ancien or {}).get("cree") else " si elle y est."))
        elif a["genre"] == "MODIFICATION":
            alertes.append(f"✏️ Agoda n° {a['num']} MODIFIÉE ({qui}, nouveau séjour {sejour}, {a['adultes']} adulte(s)) : corrigez-la dans Amenitiz.")
        elif a["hotel"] != "rocade":
            alertes.append(f"⚠️ Agoda n° {a['num']} pour {'La Métairie' if a['hotel'] == 'metairie' else 'un hôtel non reconnu'} ({qui}, {sejour}) : "
                           "le robot ne crée automatiquement que pour La Rocade : à mettre dans Amenitiz à la main.")
        elif not (a["nom"] and a["arrivee"] and a["depart"] and a["depart"] > a["arrivee"]):
            alertes.append(f"⚠️ Agoda n° {a['num']} : je n'ai pas pu lire le nom ou les dates (« {e['objet'][:80]} ») : à mettre dans Amenitiz à la main.")
        elif a["nb_chambres"] > 1:
            alertes.append(f"⚠️ Agoda n° {a['num']} : {a['nb_chambres']} chambres réservées ({qui}, {sejour}) : à mettre dans Amenitiz à la main.")
        elif a["depart"] <= date.today().isoformat():
            pass  # sejour deja fini
        else:
            resas[a["num"]]["a_creer"] = True
    # Liste des creations pour le robot (une chambre choisie par le Coeur, selon le nombre de personnes)
    robot = P.lire(P.chemin("robot.json"), {}); faits = set(P.lire(P.chemin("faits.json"), []))
    a_creer, pris = [], []
    for num, a in resas.items():
        cle = f"agoda-{num}"
        if not a.get("a_creer") or a.get("genre") == "ANNULATION": continue
        if cle in faits or (robot.get(cle) or {}).get("ok"):
            if not a.get("cree"):
                a["cree"] = True; info = (robot.get(cle) or {}).get("info", "")
                if cle not in annonces:
                    alertes.append(f"✅ Réservation Agoda n° {num} créée automatiquement dans Amenitiz : {a['prenom']} {a['nom']}, "
                                   f"{_fr(a['arrivee'])} → {_fr(a['depart'])}, {a['adultes']} adulte(s) ({info[:80]}).")
                    annonces.add(cle)
            continue
        if (robot.get(cle) or {}).get("essais", 0) >= 3:
            if cle + "-echec" not in annonces:
                alertes.append(f"⚠️ Agoda n° {num} ({a['prenom']} {a['nom']}, {_fr(a['arrivee'])} → {_fr(a['depart'])}) : le robot n'a pas réussi à la créer "
                               f"({(robot.get(cle) or {}).get('info', '')[:120]}). À mettre dans Amenitiz à la main.")
                annonces.add(cle + "-echec")
            continue
        du, au = date.fromisoformat(a["arrivee"]), date.fromisoformat(a["depart"])
        arrivee = max(du, date.today())
        nbp = max(1, a.get("adultes") or 2) + (a.get("enfants") or 0)
        ch = P.chambre_libre([], pris, arrivee, au, nbp)
        if ch: pris.append((ch, arrivee, au))
        prix = a.get("prix")
        com = (f"{ch or '?'} OK // AGODA {num} // {a['nom'].upper()} {a['prenom']} // payé Agoda (prépayé"
               + (f" {prix:.2f} €".replace(".", ",") if prix else "") + f") // {nbp} pers. // créé auto")
        a_creer.append({"type": "creer", "cle": cle, "organisme": "AGODA", "nom": a["nom"].upper(), "prenom": a["prenom"],
                        "arrivee": arrivee.isoformat(), "depart": au.isoformat(), "nuits": (au - arrivee).days,
                        "adultes": max(1, a.get("adultes") or 2), "enfants": a.get("enfants") or 0, "chambre": ch, "personnes": nbp,
                        "prix": prix, "commentaire": com, "email": a.get("objet", "")[:100]})
    ecrire(chemin("a-creer.json"), a_creer)
    st.update(vus=list(vus)[-3000:], resas=dict(list(resas.items())[-500:]), annonces=list(annonces)[-1000:], controle=datetime.now().strftime("%d/%m/%Y %H:%M"))
    ecrire(chemin("etat.json"), st)
    if alertes:
        envoyer_mail(r, pour, "Projet 2027 : réservations Agoda", "Bonjour Ivo,\n\n" + "\n\n".join(alertes) + "\n\nLe serveur Projet 2027")
    # Controle automatique : boite illisible -> Ivo prevenu une fois (et quand c'est regle)
    signaler("agoda", [f"La boîte {x} ne s'ouvre pas pour lire Agoda" for x in err], r, "les e-mails Agoda ne sont plus lus",
             "Vérifiez le code de la boîte dans les Réglages du Cœur.")
    return f"{nouveaux} nouvel(s) e-mail(s) Agoda ; {len(a_creer)} réservation(s) en attente de création ; {len(alertes)} message(s) à Ivo" + (f" ; erreurs : {'; '.join(err)}" if err else "")

def _fr(iso):
    try: return date.fromisoformat(iso).strftime("%d/%m/%Y")
    except Exception: return iso or "?"
