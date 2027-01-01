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

def corriger_noms():
    """02/01/2027 (Ivo) : le vin s'appelle « Malepère ». Corrige sur le serveur, puis le pont met la meme carte a Pamiers (QR codes)."""
    import re
    try:
        b = carte_octets(); n = re.sub(rb"Malp(?=\xc3\xa8re|\\u00[eE]8re)", b"Malep", b)
        if n != b: enregistrer_carte(n, "serveur")
    except Exception as x: print("carte, correction du nom :", type(x).__name__, flush=True)

def boucle_copie():
    importer(True)
    while True:
        corriger_noms()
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

def direct(heures=12):
    """Commandes des dernieres heures pour l'ecran /commandes (a servir d'abord, la plus ancienne en premier)."""
    lim = datetime.fromtimestamp(time.time() - heures * 3600).strftime("%Y-%m-%d %H:%M:%S")
    l = [{"numero": c["numero"], "table": nom_table(c["table"]), "heure": c["heure"][11:16], "fait": bool(c.get("fait")), "commentaire": c.get("commentaire") or "",
          "lignes": [{"qte": x["qte"], "nom": x["nom"], "note": x["note"]} for x in c["lignes"]], "total": round(sum(x["qte"] * x["prix"] for x in c["lignes"]), 2)}
         for c in commandes() if c["heure"] >= lim]
    # commandes de la demonstration (/demo) : numero D1, D2...
    l += [{"numero": f"D{c['numero']}", "table": "DÉMO – " + nom_table(c["table"]), "heure": c["h"][11:16], "fait": bool(c.get("fait")), "commentaire": c.get("commentaire") or "",
           "lignes": [{"qte": x["qte"], "nom": x["nom"], "note": x["note"]} for x in c["lignes"]], "total": round(sum(x["qte"] * x["prix"] for x in c["lignes"]), 2)}
          for c in lire(chemin("demo.json"), {}).get("liste", []) if c.get("h", "") >= lim]
    return sorted(l, key=lambda c: (c["fait"], c["heure"], str(c["numero"])))

def marquer_fait(numero, fait):
    numero = str(numero)
    with VERROU:
        if numero.startswith("D"):
            d = lire(chemin("demo.json"), {"n": 0, "liste": []})
            for c in d["liste"]:
                if f"D{c['numero']}" == numero: c["fait"] = bool(fait)
            ecrire(chemin("demo.json"), d); return
        liste = commandes()
        for c in liste:
            if str(c["numero"]) == numero: c["fait"] = bool(fait)
        ecrire(chemin("commandes.json"), liste)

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
    try:
        direct()
        if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "commandes.html")): raise RuntimeError("page absente")
    except Exception as x: a.append(f"L'écran des commandes en direct ne marche plus ({str(x)[:60]})")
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


# ---------------- Demonstration (25/12/2026, demande d'Ivo) ----------------
# Pour montrer le logiciel (ex. a la Maison du Haut Salat, Seix) sans toucher au vrai restaurant de La Rocade :
# https://menu.200-234-73-222.sslip.io/demo?tablette=1 (meme carte, meme page client). Les commandes de la demo
# ne vont PAS dans les vraies commandes ni a Pamiers : les 3 tickets (cuisine, reception, facture de demonstration
# sans valeur comptable) sont mis en PDF et imprimes sur l'imprimante du 1er etage de La Metairie (impressions.py).
DEMO_POSTE = "DESKTOP-TKO2OLM"
DEMO_NOM = "DÉMONSTRATION"
DEMO_SCRIPT = ("<script>(function(){function m(u){try{return String(u).indexOf('api/order')>=0}catch(e){return false}}"
               "var f=window.fetch;if(f){window.fetch=function(u,o){if(m(u&&u.url?u.url:u)){o=o||{};var h=o.headers;"
               "if(h&&typeof Headers!=='undefined'&&h instanceof Headers){h.set('X-Demo','1')}else{o.headers=Object.assign({},h||{},{'X-Demo':'1'})}}"
               "return f.call(this,u,o)}}var op=XMLHttpRequest.prototype.open,se=XMLHttpRequest.prototype.send;"
               "XMLHttpRequest.prototype.open=function(a,u){this._d=m(u);return op.apply(this,arguments)};"
               "XMLHttpRequest.prototype.send=function(){if(this._d){try{this.setRequestHeader('X-Demo','1')}catch(e){}}return se.apply(this,arguments)}})();</script>")


def page_demo():
    with open(chemin("index.html"), "rb") as h: t = h.read().decode("utf-8", "replace")
    t = t.replace("Hôtel La Rocade", "Restaurant – démonstration").replace("Hotel La Rocade", "Restaurant – démonstration")
    if "<head>" in t: t = t.replace("<head>", "<head>" + DEMO_SCRIPT, 1)
    else: t = DEMO_SCRIPT + t
    return t.encode("utf-8")


def _pdf_texte(pages):
    """PDF A4 tres simple (Helvetica). pages = liste de listes de (taille, gras, texte)."""
    def enc(s):
        b = str(s).encode("cp1252", "replace")
        return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    objs = [None, None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for lignes in pages:
        y = 800; flux = b"BT\n"
        for taille, gras, texte in lignes:
            y -= int(taille * 1.45)
            if y < 40: break
            flux += b"/F%d %d Tf 1 0 0 1 50 %d Tm (" % (2 if gras else 1, taille, y) + enc(texte) + b") Tj\n"
        flux += b"ET"
        objs.append(b"<< /Length %d >>\nstream\n" % len(flux) + flux + b"\nendstream")
        objs.append(None); kids.append(len(objs))
        objs[-1] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>" % (len(objs) - 1))
    objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[1] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kids) + b"] /Count %d >>" % len(kids)
    out = b"%PDF-1.4\n"; pos = []
    for i, o in enumerate(objs, 1):
        pos.append(len(out)); out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % p for p in pos)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return out


def _coupe(t, n=52):
    mots, l, out = str(t).split(), "", []
    for w in mots:
        if len(l) + len(w) + 1 > n and l: out.append(l); l = w
        else: l = (l + " " + w).strip()
    return out + ([l] if l else [])


# ----- Stock de la demonstration (Ivo, 25/12/2026) : decompte a chaque commande, le plat disparait de la carte a 0 -----
# Separe du vrai stock de Pamiers (gere par le logiciel de Pamiers, page « Changer la carte »).
STOCK_DEMANDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recherches", "demo-stock.json")

def _simple(t):
    import unicodedata
    return " ".join("".join(c for c in unicodedata.normalize("NFD", str(t or "").replace("œ", "oe")) if unicodedata.category(c) != "Mn").lower().split())

def stock_demo_charger():
    """app/recherches/demo-stock.json {"id", "stock": {"debut du nom": nombre}} : une seule fois par id. Toutes les tailles d'un plat partagent le meme stock."""
    d = lire(STOCK_DEMANDE, {})
    with VERROU:
        if d.get("id") and lire(chemin("demo-stock.json"), {}).get("id") != d["id"]:
            ecrire(chemin("demo-stock.json"), {"id": d["id"], "depart": d["stock"], "reste": dict(d["stock"])})

def _groupe(nom, reste): return next((k for k in reste if _simple(nom).startswith(_simple(k))), None)

def epuises_demo():
    r = lire(chemin("demo-stock.json"), {}).get("reste", {}); _, par_id = carte(); vrais = set(lire(chemin("epuises.json"), []))
    g = {i: _groupe(p["name"], r) for i, p in par_id.items()}
    return sorted([i for i in par_id if (r[g[i]] <= 0 if g[i] else i in vrais)])

def carte_demo():
    """La carte sans les plats finis."""
    m, _ = carte(); fini = set(epuises_demo())
    m["categories"] = [dict(c, items=[i for i in c.get("items", []) if i["id"] not in fini]) for c in m.get("categories", [])]
    return json.dumps(m, ensure_ascii=False).encode("utf-8")

def _decompter_demo(lignes):
    """Sous VERROU. Refuse la commande s'il n'y en a plus assez, sinon enleve du stock."""
    s = lire(chemin("demo-stock.json"), {}); r = s.get("reste", {}); voulu = {}
    for l in lignes:
        k = _groupe(l["nom"], r)
        if k: voulu[k] = voulu.get(k, 0) + l["qte"]
    for k, q in voulu.items():
        if q > r[k]: raise ValueError(f"INDISPO:{k}" + (f" (il en reste {r[k]})" if r[k] > 0 else ""))
    if voulu:
        for k, q in voulu.items(): r[k] -= q
        ecrire(chemin("demo-stock.json"), s)

def commande_demo(corps):
    """Commande de la demonstration : 3 tickets en PDF vers l'imprimante du 1er etage de La Metairie."""
    m, par_id = carte(); lignes = []
    for it in corps.get("items", [])[:80]:
        p = par_id.get(it.get("id"))
        if not p: continue
        q = max(1, min(int(it.get("qty") or 1), 50))
        lignes.append({"nom": p["name"] + (f" ({p['size']})" if p.get("size") else ""), "qte": q, "prix": float(p["price"]),
                       "note": str(it.get("note") or "")[:300], "g": p.get("g"), "alcool": bool(p.get("alcool"))})
    if not lignes: return None
    table = int(corps.get("table") or 0); com = str(corps.get("comment") or "")[:300]
    with VERROU:
        d = lire(chemin("demo.json"), {"n": 0, "liste": []}); oid = str(corps.get("orderId") or "")[:60]
        for c in d["liste"]:
            if oid and c.get("orderId") == oid: return c
        if not oid.startswith("reimp-"): _decompter_demo(lignes)
        d["n"] += 1; n = d["n"]
        c = {"numero": n, "orderId": oid, "table": table, "heure": datetime.now().strftime("%d/%m/%Y %H:%M"), "nb": len(lignes), "h": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "lignes": lignes, "commentaire": com}
        d["liste"] = (d["liste"] + [c])[-200:]; ecrire(chemin("demo.json"), d)
    tete = [(16, True, DEMO_NOM), (22, True, nom_table(table)), (12, False, f"{c['heure']} · commande n° {n}"), (10, False, " ")]
    cuis = [(20, True, "BON DE CUISINE")] + tete
    for l in sorted(lignes, key=lambda l: l["g"] == "boisson"):
        cuis.append((16, l["g"] != "boisson", f"{l['qte']} × {l['nom']}"))
        cuis += [(12, False, "     " + x) for x in _coupe(l["note"])]
    if com: cuis += [(12, True, "Remarque :")] + [(12, False, x) for x in _coupe(com)]
    tot = sum(l["qte"] * l["prix"] for l in lignes)
    rec = [(20, True, "TICKET RÉCEPTION")] + tete + [(13, False, f"{l['qte']} × {l['nom']}  ....  {eur(l['qte'] * l['prix'])}") for l in lignes]
    rec += [(10, False, " "), (16, True, f"TOTAL : {eur(tot)}")]
    taux = {}
    for l in lignes:
        tx = 20 if l["alcool"] else 10; taux[tx] = taux.get(tx, 0) + l["qte"] * l["prix"]
    fac = [(20, True, "FACTURE (DÉMONSTRATION)"), (11, False, "Exemple sans valeur comptable - aucune vente réelle")] + tete
    fac += [(13, False, f"{l['qte']} × {l['nom']}  ....  {eur(l['qte'] * l['prix'])}") for l in lignes] + [(10, False, " ")]
    for tx, ttc in sorted(taux.items()):
        fac.append((12, False, f"TVA {tx} % : HT {eur(ttc / (1 + tx / 100))} · TVA {eur(ttc - ttc / (1 + tx / 100))} · TTC {eur(ttc)}"))
    fac += [(14, True, f"Total HT : {eur(sum(t / (1 + x / 100) for x, t in taux.items()))}"), (16, True, f"Total TTC : {eur(tot)}")]
    import impressions as I
    I.ajouter_pdf(DEMO_POSTE, f"Demo commande {n} - {nom_table(table)}.pdf", _pdf_texte([cuis, rec, fac]), "Démonstration du menu QR")
    return c


def page_qr_demo(hote):
    url = f"https://{hote}/demo?tablette=1"
    return ("<!doctype html><html lang=fr><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Démonstration menu QR</title><style>body{font-family:system-ui,sans-serif;text-align:center;background:#1b1b1b;color:#fff;margin:0;padding:30px}"
            "h1{font-size:40px;margin:10px}p{font-size:22px}#qr{background:#fff;display:inline-block;padding:22px;border-radius:16px;margin:20px}"
            "a{color:#ffd54f;font-size:18px}</style><h1>Commandez au restaurant</h1>"
            "<p>1. Scannez ce code avec l'appareil photo du téléphone<br>2. Choisissez la table, puis les plats<br>3. Validez : les tickets s'impriment ici</p>"
            "<div id=qr></div><p><a href='" + url + "'>" + url + "</a></p>"
            "<script src='https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js'></script>"
            "<script>new QRCode(document.getElementById('qr'),{text:'" + url + "',width:380,height:380,correctLevel:QRCode.CorrectLevel.M})</script></html>").encode("utf-8")


DEMO_DEMANDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recherches", "demo.json")

def demo_reimprimer():
    """app/recherches/demo.json {"id", "depuis": "AAAA-MM-JJ HH:MM"} : recopie en demonstration (1er etage de La Metairie)
    les vraies commandes recues depuis cette heure (une seule fois par id). Sert si une commande de la demo est partie
    dans le vrai restaurant."""
    d = lire(DEMO_DEMANDE, {})
    if not d.get("id"): return
    fait = lire(chemin("demo-fait.json"), [])
    if d["id"] in fait: return
    n = 0
    for c in commandes():
        if c.get("brut") and c["heure"][:16] >= str(d.get("depuis", "9999")):
            corps = dict(c["brut"]); corps["orderId"] = f"reimp-{d['id']}-{c['numero']}"
            if commande_demo(corps): n += 1
    ecrire(chemin("demo-fait.json"), (fait + [d["id"]])[-50:])
    e = lire(chemin("demo.json"), {"n": 0, "liste": []}); e["reimpression"] = f"{d['id']} : {n} commande(s) le {datetime.now():%d/%m %H:%M}"
    ecrire(chemin("demo.json"), e)

def etat_demo():
    """Pour /sante (aucune donnee client) : commandes de la demonstration et derniere vraie commande."""
    d = lire(chemin("demo.json"), {"n": 0, "liste": []}); cs = commandes(); der = cs[-1] if cs else {}
    s = lire(chemin("demo-stock.json"), {}); r = s.get("reste", {}); _, par_id = carte()
    return {"stock_demo": {k: {"reste": v, "plats": [p["name"] for p in par_id.values() if _groupe(p["name"], r) == k]} for k, v in r.items()}, "demo_nb": d.get("n", 0), "demo_derniere": (d.get("liste") or [{}])[-1].get("heure"), "reimpression": d.get("reimpression"),
            "reelle_derniere": {"numero": der.get("numero"), "heure": der.get("heure"), "table": der.get("table"), "pamiers": (der.get("pamiers") or {}).get("heure")}}

def boucle_demo():
    while True:
        try: stock_demo_charger()
        except Exception: pass
        try: demo_reimprimer()
        except Exception: pass
        time.sleep(20)
