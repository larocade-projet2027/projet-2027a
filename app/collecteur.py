# Projet 2027 - « Collecteur 2027 » : toutes les boites mail au meme endroit, triees automatiquement.
# Lecture seule : rien n'est jamais modifie dans les boites (Gmail, GMX et ses boites ramassees, future adresse unique).
import email.utils, json, os, re, unicodedata
from datetime import datetime

DATA = "/data"
GMAIL = os.path.join(DATA, "collecteur-gmail.json")
GMX = os.path.join(DATA, "gmx-attente.json")

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False)
    os.replace(t, f)

def n(t): return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")

CATEGORIES = [
    ("urgent", "🔴 Urgent", r"mise en demeure|relance|impaye|huissier|dernier rappel|retard de paiement|rejet|refus|suspension|resiliation|contentieux|urgent"),
    ("social", "🏨 115 / Département", r"herissonbellor|siao|115|ariege\.fr|conseil departemental|prise en charge|\bpec\b|chorus"),
    ("resa", "🛏 Réservations", r"booking\.com|expedia|agoda|airbnb|amenitiz|hotels\.com|reservation|annulation|arrivee|sejour"),
    ("admin", "🏛 Administratif", r"impots|dgfip|urssaf|tese|caf\.fr|ameli|msa|mairie|prefecture|taxe|tva|cfe|declaration|qonto|caisse ?d.?epargne|banque|assurance|keobiz|schindler|inpi|infogreffe|edf|engie|orange|free\.fr|sfr"),
    ("factures", "🧾 Factures / fournisseurs", r"facture|devis|commande|avoir|bon de livraison|paiement|reglement|vosfactures|metro|promocash|transgourmet"),
    ("pub", "📢 Publicité", r"newsletter|promo|offre|soldes|black friday|webinar|decouvrez|unsubscribe|desabonner|no-?reply.*(news|marketing)|%|gratuit|-\d+ ?%"),
]

def classer(de, objet):
    t = n(de) + " | " + n(objet)
    for cle, nom, motif in CATEGORIES:
        if re.search(motif, t): return cle
    return "autres"

NOMS = dict((c, nom) for c, nom, _ in CATEGORIES); NOMS["autres"] = "✉️ Autres"

def ajouter_gmail(items):
    liste = lire(GMAIL, []); ids = {x["id"] for x in liste}
    for it in items:
        if it["id"] not in ids: liste.append(it); ids.add(it["id"])
    ecrire(GMAIL, liste[-3000:])

def quand(d):
    try: return email.utils.parsedate_to_datetime(d).astimezone()
    except Exception: return None

def tout():
    out = []
    for src in (lire(GMAIL, []), lire(GMX, [])):
        for x in src:
            q = quand(x.get("date", "")); c = classer(x.get("de", ""), x.get("objet", ""))
            boite = re.sub(r"&[A-Za-z0-9+,]*-", "", x.get("boite", "")).replace('"', "")  # noms de dossiers GMX lisibles
            if " / " in boite:
                compte, dossier = boite.split(" / ", 1)
                boite = compte if dossier.strip().upper() == "INBOX" else dossier
            out.append(dict(x, cat=c, boite=boite, ts=q.timestamp() if q else 0,
                            jour=q.strftime("%d/%m %H:%M") if q else ""))
    vus = set(); uniq = []
    for x in sorted(out, key=lambda x: -x["ts"]):
        k = x["id"] or (x["objet"] + x["de"])
        if k in vus: continue
        vus.add(k); uniq.append(x)
    return uniq
