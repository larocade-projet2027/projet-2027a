# Projet 2027 - Restaurant La Rocade : menu QR des clients, commandes, 3 tickets (cuisine, reception, facture).
# Copie du logiciel de Pamiers (C:\CommandeQR). Tant que la source est "pamiers", la carte est recopiee
# toutes les 10 minutes depuis l'ordinateur de Pamiers (ou Ivo la modifie a la voix).
import html, json, os, threading, time, urllib.request
from datetime import datetime

DOSSIER = "/data/restaurant"
SOURCE = "https://desktop-k6p91ar.tail8b5064.ts.net"
FICHIERS = ["index.html", "fonts.css", "fonts/f1.woff2", "fonts/f2.woff2", "fonts/f3.woff2", "fonts/f4.woff2", "fonts/f5.woff2", "menu.json"]
ATTENTE_TABLE = 90  # secondes : les commandes d'une meme table sont regroupees sur un seul ticket
HOTEL = ["Hôtel La Rocade", "18 impasse Lavoisier, 09100 Pamiers", "SASU PIC 09 - SIREN 918377763", "TVA FR09918377763",
         "hotelrocade@gmx.fr - www.hotelrocade.com - 06 60 89 84 17"]
VERROU = threading.Lock()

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
        for f in (FICHIERS if tout or not os.path.exists(chemin("index.html")) else ["menu.json"]):
            with urllib.request.urlopen(f"{SOURCE}/{'' if f == 'index.html' else f}", timeout=30) as h: b = h.read()
            if f == "menu.json": json.loads(b)  # verifie que la carte est valide avant de la remplacer
            os.makedirs(os.path.dirname(chemin(f)), exist_ok=True)
            with open(chemin(f) + ".tmp", "wb") as h: h.write(b)
            os.replace(chemin(f) + ".tmp", chemin(f))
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
             "commentaire": str(corps.get("comment") or "")[:300], "lignes": lignes, "ticket": None}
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
