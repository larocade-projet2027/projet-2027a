# Projet 2027 - Restaurant La Rocade : menu QR des clients, commandes, 3 tickets (cuisine, reception, facture).
# Copie du logiciel de Pamiers (C:\CommandeQR). Tant que la source est "pamiers", la carte est recopiee
# toutes les 10 minutes depuis l'ordinateur de Pamiers (ou Ivo la modifie a la voix).
import hashlib, hmac, html, json, os, threading, time, urllib.request
from datetime import datetime

DOSSIER = "/data/restaurant"
SOURCE = "https://desktop-k6p91ar.tail8b5064.ts.net"
FICHIERS = ["index.html", "fonts.css", "fonts/f1.woff2", "fonts/f2.woff2", "fonts/f3.woff2", "fonts/f4.woff2", "fonts/f5.woff2", "menu.json"]
ATTENTE_TABLE = 90  # secondes : les commandes d'une meme table sont regroupees sur un seul ticket
HOTEL = ["Hôtel La Rocade", "18 impasse Lavoisier, 09100 Pamiers", "SASU PIC 09 - SIREN 918377763", "TVA FR09918377763",
         "hotelrocade@gmx.fr - www.hotelrocade.com - 06 60 89 84 17"]
VERROU = threading.Lock()
# Pont avec l'ordinateur de Pamiers (impression sur la Brother + carte dans les deux sens).
# Seule l'empreinte de la cle est ici (depot public) ; la cle elle-meme est dans C:\CommandeQR\pont-cle.txt a Pamiers.
CLE_PONT_EMPREINTE = "4492a45088509e630accf229fb6a5d43cd24769a051653d390bea1cc1724840a"
ATTENTE_ALERTE = 300  # secondes : au-dela, une commande non imprimee a Pamiers devient une alerte

def chemin(*p): return os.path.join(DOSSIER, *p)

def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d

def ecrire(f, v):
    os.makedirs(os.path.dirname(f), exist_ok=True); t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)

def etat():
    return lire(chemin("etat.json"), {"source": "pamiers", "derniere_copie": None, "erreur": None})

def importer(tout=True):
    """Recopie la carte (et la page client) depuis l'ordinateur de Pamiers."""
    e = etat()
    try:
        liste = FICHIERS if tout or not os.path.exists(chemin("index.html")) else ["menu.json"]
        if pont_actif(): liste = [f for f in liste if f != "menu.json"]  # la carte passe alors par le pont
        for f in liste:
            with urllib.request.urlopen(f"{SOURCE}/{'' if f == 'index.html' else f}", timeout=30) as h: b = h.read()
            if f == "menu.json": json.loads(b)  # verifie que la carte est valide avant de la remplacer
            os.makedirs(os.path.dirname(chemin(f)), exist_ok=True)
            with open(chemin(f) + ".tmp", "wb") as h: h.write(b)
            os.replace(chemin(f) + ".tmp", chemin(f))
        if not pont_actif():
            with urllib.request.urlopen(f"{SOURCE}/api/epuises", timeout=20) as h: ecrire(chemin("epuises.json"), json.loads(h.read()))
        e.update(derniere_copie=datetime.now().strftime("%d/%m/%Y %H:%M"), erreur=None)
    except Exception as x:
        e["erreur"] = f"{datetime.now():%d/%m %H:%M} : copie impossible depuis Pamiers ({str(x)[:80]})"
    ecrire(chemin("etat.json"), e); return e

def boucle_copie():
    importer(True)
    while True:
        time.sleep(600)
        if etat().get("source") == "pamiers": importer(False)

def carte():
    m = lire(chemin("menu.json"), {"categories": []}); par_id = {}
    for c in m.get("categories", []):
        for i in c.get("items", []): par_id[i["id"]] = dict(i, categorie=c["name"])
    return m, par_id

def commandes(): return lire(chemin("commandes.json"), [])

def nouvelle_commande(corps):
    m, par_id = carte()
    lignes = []
    for it in corps.get("items", [])[:80]:
        p = par_id.get(it.get("id"))
        if not p: continue
        if p.get("off") or p.get("id") in set(lire(chemin("epuises.json"), [])): raise ValueError("INDISPO:" + p["name"])
        q = max(1, min(int(it.get("qty") or 1), 50))
        lignes.append({"id": p["id"], "nom": p["name"] + (f" ({p['size']})" if p.get("size") else ""), "qte": q, "prix": float(p["price"]),
                       "note": str(it.get("note") or "")[:300], "g": p.get("g"), "alcool": bool(p.get("alcool"))})
    if not lignes: return None
    table = int(corps.get("table") or 0)
    with VERROU:
        liste = commandes(); oid = str(corps.get("orderId") or "")[:60]
        for c in liste:
            if oid and c.get("orderId") == oid: return c  # renvoi du meme envoi : pas de doublon
        num = max([c["numero"] for c in liste] or [0]) + 1
        c = {"numero": num, "orderId": oid, "table": table, "heure": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             "commentaire": str(corps.get("comment") or "")[:300], "lignes": lignes, "ticket": None, "pamiers": None,
             "brut": {"table": table, "comment": str(corps.get("comment") or "")[:300],
                      "items": [{"id": l["id"], "qty": l["qte"], "note": l["note"][:200]} for l in lignes][:60]}}
        liste.append(c); ecrire(chemin("commandes.json"), liste[-3000:])
    return c

def regrouper():
    """Regroupe les commandes d'une meme table arrivees a moins de 90 s : un seul bon, un seul ticket, une seule facture."""
    with VERROU:
        liste = commandes(); maintenant = time.time(); tickets = lire(chemin("tickets.json"), []); change = False
        libres = [c for c in liste if not c.get("ticket")]
        for table in sorted({c["table"] for c in libres}):
            lot = [c for c in libres if c["table"] == table]
            dernier = max(time.mktime(time.strptime(c["heure"], "%Y-%m-%d %H:%M:%S")) for c in lot)
            if maintenant - dernier < ATTENTE_TABLE: continue
            nt = max([t["numero"] for t in tickets] or [0]) + 1
            annee = datetime.now().year
            nf = max([t["facture_n"] for t in tickets if t.get("annee") == annee] or [0]) + 1
            for c in lot: c["ticket"] = nt
            tickets.append({"numero": nt, "table": table, "heure": datetime.now().strftime("%Y-%m-%d %H:%M"), "commandes": [c["numero"] for c in lot],
                            "lignes": [l for c in lot for l in c["lignes"]], "commentaires": [c["commentaire"] for c in lot if c["commentaire"]],
                            "annee": annee, "facture_n": nf, "facture": f"W{annee}-{nf:05d}", "imprime": False})
            change = True
        if change:
            ecrire(chemin("commandes.json"), liste); ecrire(chemin("tickets.json"), tickets[-3000:])

def boucle_regroupe():
    while True:
        try: regrouper()
        except Exception: pass
        time.sleep(10)

def nom_table(t): return "RÉCEPTION" if t == 0 else f"TABLE {t}"

def eur(x): return f"{x:,.2f} €".replace(",", " ").replace(".", ",")

def ticket_html(t, sorte):
    tete = f"<h2>{nom_table(t['table'])}</h2><p>{t['heure'][8:10]}/{t['heure'][5:7]} {t['heure'][11:]} · bon n° {t['numero']}</p>"
    if sorte == "cuisine":
        corps = "".join(f"<p class=l><b>{l['qte']} × {html.escape(l['nom'])}</b>" + (f"<br><i>{html.escape(l['note'])}</i>" if l['note'] else "") + "</p>"
                        for l in t["lignes"] if l["g"] != "boisson")
        corps += "".join(f"<p class=l>{l['qte']} × {html.escape(l['nom'])}" + (f" <i>{html.escape(l['note'])}</i>" if l['note'] else "") + "</p>"
                         for l in t["lignes"] if l["g"] == "boisson")
        corps += "".join(f"<p><b>Remarque :</b> {html.escape(c)}</p>" for c in t["commentaires"])
        return f"<div class=ticket><h1>BON DE CUISINE</h1>{tete}{corps}</div>"
    tot = sum(l["qte"] * l["prix"] for l in t["lignes"])
    lignes = "".join(f"<tr><td>{l['qte']} × {html.escape(l['nom'])}</td><td class=r>{eur(l['qte'] * l['prix'])}</td></tr>" for l in t["lignes"])
    if sorte == "reception":
        return f"<div class=ticket><h1>TICKET RÉCEPTION</h1>{tete}<table>{lignes}<tr class=t><td>TOTAL</td><td class=r>{eur(tot)}</td></tr></table></div>"
    taux = {}
    for l in t["lignes"]:
        tx = 20 if l["alcool"] else 10; taux[tx] = taux.get(tx, 0) + l["qte"] * l["prix"]
    tva = "".join(f"<tr><td>TVA {tx} % sur {eur(ttc)} TTC</td><td class=r>HT {eur(ttc / (1 + tx / 100))} · TVA {eur(ttc - ttc / (1 + tx / 100))}</td></tr>" for tx, ttc in sorted(taux.items()))
    ht = sum(ttc / (1 + tx / 100) for tx, ttc in taux.items())
    return (f"<div class=ticket><h1>FACTURE {t['facture']}</h1><p>{'<br>'.join(HOTEL)}</p>{tete}<table>{lignes}</table><table>{tva}"
            f"<tr class=t><td>Total HT</td><td class=r>{eur(ht)}</td></tr><tr class=t><td>Total TTC</td><td class=r>{eur(tot)}</td></tr></table></div>")

STYLE_TICKET = """<style>body{font-family:system-ui,sans-serif}.ticket{width:72mm;padding:4mm;margin:0 auto 8mm;border:1px dashed #999;page-break-after:always;font-size:14px}
.ticket h1{font-size:18px;text-align:center;margin:0 0 4px}.ticket h2{font-size:22px;text-align:center;margin:4px 0}.ticket p{margin:3px 0}.l{font-size:16px;border-bottom:1px dotted #ccc;padding:3px 0}
table{width:100%;border-collapse:collapse;margin-top:6px}td{padding:2px 0;vertical-align:top}.r{text-align:right;white-space:nowrap}.t td{font-weight:700;border-top:1px solid #000}
@media print{.ticket{border:0}.np{display:none}}</style>"""


# ---------------- Pont avec Pamiers ----------------
def cle_pont_ok(cle):
    return bool(cle) and hmac.compare_digest(hashlib.sha256(cle.encode()).hexdigest(), CLE_PONT_EMPREINTE)

# Robots Amenitiz d'autres ordinateurs (seulement les travaux /api/amz/ ; la cle reste sur l'ordinateur, ici seulement son empreinte)
ROBOTS_EMPREINTES = {"d7d9becf793f8bca36795e49d580f8516121c1f8ccff1526db650fc846bf23bf": "Metairie-etage"}
def cle_robot_ok(cle):
    """Renvoie le nom de l'ordinateur du robot (ou "" si la cle est mauvaise)."""
    if cle_pont_ok(cle): return "Pamiers"
    e = hashlib.sha256((cle or "").encode()).hexdigest()
    return next((n for k, n in ROBOTS_EMPREINTES.items() if cle and hmac.compare_digest(e, k)), "")

def pont(): return lire(chemin("pont.json"), {})

def pont_actif(minutes=15):
    t = pont().get("contact")
    return bool(t) and time.time() - t < minutes * 60

def pont_contact(**infos):
    p = pont(); p.update(infos); p["contact"] = time.time(); p["contact_txt"] = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    ecrire(chemin("pont.json"), p)

def a_imprimer():
    """Commandes recues sur le serveur, pas encore passees a l'imprimante de Pamiers."""
    out = []
    for c in commandes():
        if c.get("brut") and not c.get("pamiers"):
            corps = dict(c["brut"]); corps["orderId"] = (f"p27-{c['numero']}-" + (c.get("orderId") or ""))[:64]
            out.append({"numero": c["numero"], "corps": corps})
    return out

def marquer_imprime(numero, ok, info=""):
    with VERROU:
        liste = commandes()
        for c in liste:
            if c["numero"] == numero:
                c["pamiers"] = {"ok": bool(ok), "info": str(info)[:200], "heure": datetime.now().strftime("%d/%m %H:%M:%S")}
        ecrire(chemin("commandes.json"), liste)

def carte_octets():
    try:
        with open(chemin("menu.json"), "rb") as h: return h.read()
    except Exception: return b""

def empreinte(b): return hashlib.sha256(b).hexdigest()

def enregistrer_carte(b, origine):
    """Enregistre une nouvelle carte (verifiee), garde l'ancienne dans l'historique."""
    m = json.loads(b)
    if not m.get("categories"): raise ValueError("carte vide")
    os.makedirs(chemin("cartes"), exist_ok=True)
    ancien = carte_octets()
    if ancien:
        with open(chemin("cartes", f"carte-{datetime.now():%Y-%m-%d_%H-%M-%S}-{origine}.json"), "wb") as h: h.write(ancien)
        anciens = sorted(os.listdir(chemin("cartes")))
        for f in anciens[:-200]: os.remove(chemin("cartes", f))
    with open(chemin("menu.json") + ".tmp", "wb") as h: h.write(b)
    os.replace(chemin("menu.json") + ".tmp", chemin("menu.json"))
    p = pont(); p["carte_modifiee"] = f"{datetime.now():%d/%m/%Y %H:%M} ({'vous, sur le serveur' if origine == 'serveur' else 'ordinateur de Pamiers'})"
    ecrire(chemin("pont.json"), p)

def stock(): return lire(chemin("stock.json"), {})

def changer_stock(id_, n):
    with VERROU:
        st = stock()
        if n is None: st.pop(str(id_), None)
        else: st[str(id_)] = int(n)
        ecrire(chemin("stock.json"), st)
        q = lire(chemin("stock_envois.json"), []); q.append({"id": int(id_), "n": n}); ecrire(chemin("stock_envois.json"), q[-200:])
    return st

def stock_envois():
    with VERROU:
        q = lire(chemin("stock_envois.json"), []); ecrire(chemin("stock_envois.json"), []); return q

def alertes():
    """Ce qui ne va pas cote restaurant (lu par le controle automatique et la page)."""
    a = []
    maintenant = time.time()
    for c in commandes():
        if c.get("brut") and not c.get("pamiers"):
            if maintenant - time.mktime(time.strptime(c["heure"], "%Y-%m-%d %H:%M:%S")) > ATTENTE_ALERTE:
                a.append("Commandes du menu pas encore imprimées à Pamiers (ordinateur de Pamiers éteint ?)"); break
    return a

def boucle_alertes():
    while True:
        try:
            with open(chemin("alerte.txt") + ".tmp", "w") as h: h.write("\n".join(alertes()))
            os.replace(chemin("alerte.txt") + ".tmp", chemin("alerte.txt"))
        except Exception: pass
        time.sleep(30)
