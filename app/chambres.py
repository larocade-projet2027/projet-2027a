# Projet 2027 - Le Coeur decide l'attribution des chambres de La Rocade (10/12/2026).
# L'ordinateur de Pamiers (« bras ») envoie toutes les minutes la liste des reservations (export Amenitiz + commentaires).
# Le Coeur repond :
#   1. les numeros de chambre a ecrire dans le commentaire des nouvelles reservations (regles d'Ivo) ;
#   2. les ordres « mettre la reservation sur la bonne ligne du planning Amenitiz », executes par le robot de Chrome.
# Regles (Ivo, 04/12 et 10/12/2026) :
#  - chambre du type reserve ; si complet on monte : Superieure/Premium -> Triple -> Familiale 4 -> 151 ;
#  - Premium : la 143 d'abord, puis la 139 ; dans les autres types, la chambre libre depuis le plus longtemps (usure equilibree) ;
#  - jamais de bungalow (161-167) ; une chambre occupee dans le planning OU ecrite dans un commentaire (115, Departement...) est prise ;
#  - un numero deja ecrit dans un commentaire n'est jamais change ; le planning Amenitiz est remis sur ce numero
#    (le surbooking affiche par Amenitiz n'a pas d'importance : c'est le Coeur qui gere les chambres).
import json, os, re, time, unicodedata
from datetime import date, datetime, timedelta

DATA = "/data/chambres"
SUP = [140, 141, 142, 144, 145, 146, 147, 148, 149, 150, 154, 155, 156, 157]; PREM = [143, 139]; TRI = [101, 102, 103]
FAM = [104, 153, 105, 106]; F5 = [151]; PMR = [105, 106]; BUNG = list(range(161, 168))
TOUTES = SUP + PREM + TRI + FAM + F5 + BUNG

def chemin(*p): return os.path.join(DATA, *p)

# ----- Ordres de Claude (10/12/2026) -----
# Claude ne travaille plus sur un ordinateur : il depose ses ordres dans le dossier app/ordres/ du depot GitHub
# (seuls Ivo et Claude peuvent y ecrire). Le Coeur les lit et les distribue a ses bras (ordinateurs).
# Fichier JSON : [{"id": "unique", "type": "ligne", "ref": "6104537685", "chambre": "140"},
#                 {"id": "unique", "type": "commentaire", "ref": "6104537685", "texte": "140 OK ..."}]
# Le resultat de chaque ordre est visible sur /sante (sans donnees clients).
ORDRES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ordres")
def ordres_claude():
    out = []
    try:
        for f in sorted(os.listdir(ORDRES)):
            if f.endswith(".json"):
                try: out += [dict(o, fichier=f) for o in json.load(open(os.path.join(ORDRES, f), encoding="utf-8")) if isinstance(o, dict) and o.get("id")]
                except Exception: pass
    except Exception: pass
    return out
def lire(f, d):
    try:
        with open(f) as h: return json.load(h)
    except Exception: return d
def ecrire(f, v):
    os.makedirs(os.path.dirname(f), exist_ok=True); t = f + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(t, f)

def numeros(t):
    t = re.sub(r"(?i)an[cs]ien+\s*(n\s*°?\s*)?\d{3}", "", t or "")
    t = re.sub(r"(?i)(?:est|donn[ée]e?|gard[ée]e?s?|r[ée]serv[ée]e?s?|libres?)\s+(?:au|pour le)\s+115", "", t)
    t = re.sub(r"(?i)la\s+\d{3}\s+(?:est|reste)", "", t)
    out = []
    for m in re.findall(r"(?<![\d.,])(\d{3})(?!\d|[.,]\d)", t):  # « 103,90 € » n'est pas la chambre 103
        n = int(m)
        if n in TOUTES and n not in out: out.append(n)
    return out

def jour(s):
    try: return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except Exception: return None

def chaine_pour(typ):
    c = (typ or "").lower()
    if "low co" in c: return None
    if "premium" in c: return [PREM, TRI, FAM, F5]
    if "pmr" in c: return [PMR, FAM, F5]
    if "sup" in c: return [SUP, TRI, FAM, F5]
    if "tripl" in c: return [TRI, FAM, F5]
    if "famil" in c: return [FAM, F5]
    return None

def decider(resas, reservees, auj=None):
    """resas : [{id, nom, ci, co, chambres, chNum, commentaire, statut}] -> (commentaires a ecrire, ordres planning, problemes)"""
    auj = auj or date.today()
    occ = []
    for r in resas:
        if re.search(r"cancel|annul", (r.get("statut") or "").lower()): continue
        ci, co = jour(r.get("ci", "")), jour(r.get("co", ""))
        if not (ci and co): continue
        r["_ci"], r["_co"] = ci, co
        for n in numeros(r.get("commentaire", "")) + numeros(r.get("chNum", "")): occ.append((n, ci, co))
    for n, jusq in reservees:
        if jusq >= auj: occ.append((n, auj, jusq + timedelta(days=1)))
    # 21/12/2026 : chambres qu'Ivo dit occupees (ordre « occupee » de Claude : {"chambre": "156", "du": "AAAA-MM-JJ", "au": "AAAA-MM-JJ"})
    for o in ordres_claude():
        if o.get("type") == "occupee":
            try: occ.append((int(o["chambre"]), date.fromisoformat(o.get("du") or auj.isoformat()), date.fromisoformat(o["au"])))
            except Exception: pass
    usure = {int(k): jour(v) for k, v in lire(chemin("usure.json"), {}).items() if jour(v)}
    for n, ci, co in occ:
        fin = min(co, auj) if ci <= auj else co
        if fin <= auj and (n not in usure or usure[n] < fin): usure[n] = fin
    ecrire(chemin("usure.json"), {str(k): v.isoformat() for k, v in sorted(usure.items())})
    # 14/12/2026 : occupation de toutes les chambres, lue par pec.py pour choisir la chambre des nouveaux 115 / Departement
    ecrire(chemin("occupation.json"), [[n, a.isoformat(), b.isoformat()] for n, a, b in occ if b >= auj])
    # 21/12/2026 : liste minimale (ref, dates, chambres ; aucun nom) pour les ordres « depart » de Claude (pec.py)
    ecrire(chemin("resas-min.json"), [{"id": str(r.get("id")), "ci": r["_ci"].isoformat(), "co": r["_co"].isoformat(),
                                       "n": numeros(r.get("commentaire", "")) + numeros(r.get("chNum", ""))} for r in resas if "_ci" in r and r["_co"] >= auj - timedelta(days=3)])
    libre = lambda n, ci, co: not any(x == n and ci < b and a < co for x, a, b in occ)
    ecrits, ordres, pb = [], [], []
    for r in sorted([r for r in resas if "_ci" in r], key=lambda r: r["_ci"]):
        if r["_co"] <= auj: continue
        nom = (r.get("nom") or r.get("entreprise") or "?").strip()
        nums = numeros(r.get("commentaire", ""))
        if not nums:
            # 21/12/2026 (Ivo) : le Coeur choisit TOUJOURS la chambre lui-meme, d'apres NOTRE page (commentaires + chambres occupees),
            # jamais d'apres la chambre proposee par Amenitiz dans son planning. La ligne du planning est ensuite remise sur notre choix.
            plan = numeros(r.get("chNum", ""))
            a_moi = [(n, r["_ci"], r["_co"]) for n in plan]
            for x in a_moi:
                if x in occ: occ.remove(x)
            chaine = chaine_pour(r.get("chambres", ""))
            if not chaine and plan:  # type sans regle (low cost...) : on garde la chambre du planning seulement si elle est libre chez nous
                if all(libre(n, r["_ci"], r["_co"]) for n in plan):
                    occ.extend(a_moi)
                    ecrits.append({"id": r["id"], "texte": (" + ".join(map(str, plan)) + " (planning Amenitiz) " + (r.get("commentaire") or "")).strip(), "nom": nom}); continue
                pb.append({"cle": f"plan-occupe-{r['id']}", "texte": f"🛏️ {nom} ({r['_ci']:%d/%m}-{r['_co']:%d/%m}) : Amenitiz l'a mis en {', '.join(map(str, plan))}, mais cette chambre est occupée sur notre page. À régler à la main."}); continue
            if not chaine: continue
            m = re.match(r"\s*(\d+)", r.get("chambres", "")); nb = int(m.group(1)) if m else 1
            pris = []
            for _ in range(nb):
                choix = None
                for g in chaine:
                    cands = [n for n in g if n not in pris and libre(n, r["_ci"], r["_co"])]
                    if cands:
                        choix = cands[0] if g is PREM else sorted(cands, key=lambda n: (usure.get(n, date(2000, 1, 1)), g.index(n)))[0]
                        break
                if choix: pris.append(choix); occ.append((choix, r["_ci"], r["_co"]))
            if len(pris) < nb:
                pb.append({"cle": f"aucune-{r['id']}", "texte": f"🛏️ Aucune chambre libre pour {nom} ({r['_ci']:%d/%m}-{r['_co']:%d/%m}, {r.get('chambres')}) : à régler à la main."}); continue
            ecrits.append({"id": r["id"], "texte": (" + ".join(map(str, pris)) + " (attribuée par le Cœur) " + (r.get("commentaire") or "")).strip(), "nom": nom})
            nums = pris
        # Planning Amenitiz : une reservation d'une seule chambre doit etre sur la ligne de sa vraie chambre
        plan = numeros(r.get("chNum", ""))
        if len(nums) == 1 and plan != nums and re.match(r"\s*1\s*x", r.get("chambres") or "1 x"):
            ordres.append({"cle": f"ligne-{r['id']}-{nums[0]}", "ref": str(r["id"]), "chambre": str(nums[0]), "qui": nom, "avant": ",".join(map(str, plan)) or "aucune"})
    return ecrits, ordres, pb


# ----- « Facture Sandra » obligatoire (Ivo, 12/12/2026) -----
# Tout client 115 ou Conseil Departemental (dans le nom OU le commentaire) doit avoir « FACTURE SANDRA 115 »
# (ou « Facture Sandra Conseil Départemental ») dans son commentaire : sinon pas de facture et la chambre est faite pour rien.
# Le Coeur le verifie a chaque envoi de Pamiers (toutes les minutes) et le rajoute tout seul ; un ordre de Claude
# qui change le commentaire ne peut jamais l'enlever.
def _n(t): return unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()
def organisme_social(*textes):
    t = _n(" ".join(x or "" for x in textes))
    if re.search(r"prefecture", t): return None
    if re.search(r"(?<![\d.,])115(?!\d|[.,]\d)", t): return "115"
    if re.search(r"cons[ei]\w*\s*d|depart?e?m[ae]nt[ae]l", t): return "CD"
    return None
def a_facture_sandra(texte): t = _n(texte); return "factur" in t and "sandra" in t
LIB_SANDRA = {"115": "FACTURE SANDRA 115", "CD": "Facture Sandra Conseil Départemental"}
def avec_sandra(texte, org):
    texte = (texte or "").strip()
    if not org or a_facture_sandra(texte): return texte
    return (texte + " // " + LIB_SANDRA[org]).strip(" /")

def recevoir(f):
    """Appele par Pamiers (POST /api/pont/resas) ; renvoie les commentaires a ecrire."""
    resas = [r for r in f.get("resas", []) if isinstance(r, dict)][:3000]
    res = []
    for l in f.get("reservees", []) or []:
        try: n, j = str(l).split(";")[:2]; res.append((int(n), date.fromisoformat(j.strip()[:10])))
        except Exception: pass
    ecrits, ordres, pb = decider(resas, res)
    pb += doublons(resas)
    robot = lire(chemin("robot.json"), {})
    ordres = [o for o in ordres if not (robot.get(o["cle"]) or {}).get("ok") and (robot.get(o["cle"]) or {}).get("essais", 0) < 3]
    for o in ordres:
        x = robot.get(o["cle"])
        if x and x.get("essais", 0) >= 3 and not x.get("ok"):
            pb.append({"cle": "ligne-ko-" + o["cle"], "texte": f"🛏️ Le robot n'arrive pas à mettre {o['qui']} sur la ligne {o['chambre']} du planning Amenitiz : {x.get('info', '')}"})
    journal = lire(chemin("journal.json"), [])
    for e in ecrits: journal.append({"quand": datetime.now().strftime("%d/%m %H:%M"), "texte": f"{e['nom']} -> {e['texte'][:40]}"})
    ecrire(chemin("journal.json"), journal[-300:])
    ecrire(chemin("etat.json"), {"recu": time.time(), "quand": datetime.now().strftime("%d/%m/%Y %H:%M"), "nb": len(resas), "ordres": ordres, "problemes": pb, "ecrits": ecrits})
    faits = lire(chemin("ordres-faits.json"), {})
    ecr = [{"id": e["id"], "texte": e["texte"]} for e in ecrits]
    par_id = {str(r.get("id")): r for r in resas}
    for o in ordres_claude():
        if o.get("type") == "commentaire" and o["id"] not in faits:
            r = par_id.get(str(o.get("ref"))) or {}
            txt = str(o.get("texte", ""))[:2000]
            txt = avec_sandra(txt, organisme_social(r.get("nom"), r.get("entreprise"), r.get("commentaire"), txt))
            ecr.append({"id": str(o.get("ref")), "texte": txt, "force": True})
            faits[o["id"]] = {"ok": True, "info": "envoyé à Pamiers", "quand": time.strftime("%d/%m/%Y %H:%M")}
    ecrire(chemin("ordres-faits.json"), faits)
    # Controle automatique : « facture Sandra » manquant sur un client 115 / Conseil Departemental present ou a venir
    deja = {str(e["id"]) for e in ecr}
    for r in resas:
        if str(r.get("id")) in deja or re.search(r"cancel|annul", (r.get("statut") or "").lower()): continue
        co = jour(r.get("co", ""))
        if not co or co <= date.today(): continue
        com = r.get("commentaire") or ""
        org = organisme_social(r.get("nom"), r.get("entreprise"), com)
        if org and not a_facture_sandra(com):
            ecr.append({"id": str(r["id"]), "texte": avec_sandra(com, org)[:2000], "force": True})
            journal.append({"quand": datetime.now().strftime("%d/%m %H:%M"), "texte": f"Facture Sandra {org} rajouté : réf. {r['id']}"})
            ecrire(chemin("journal.json"), journal[-300:])
    return {"ok": True, "ecrire": ecr}

# ----- Doublons (Ivo, 14/12/2026 : « il ne faut plus que ca arrive ») -----
# Deux reservations pas annulees, au meme nom (sans « 115 », « Mme »...), dont les sejours se chevauchent :
# on previent Ivo tout de suite (une seule fois), avec les deux references, pour annuler celle en trop.
def _nom_cle(r):
    t = _n((r.get("nom") or "") + " " + (r.get("entreprise") or ""))
    t = re.sub(r"\b(115|mme|mr|m|madame|monsieur|mlle|conseil|departemental|departement|prefecture|facture|sandra|special)\b", " ", t)
    return " ".join(sorted(w for w in re.findall(r"[a-z]{2,}", t)))
def doublons(resas):
    vus, pb = {}, []
    for r in resas:
        if re.search(r"cancel|annul", (r.get("statut") or "").lower()): continue
        ci, co = jour(r.get("ci", "")), jour(r.get("co", ""))
        k = _nom_cle(r)
        if not (ci and co and k) or co <= date.today(): continue
        for x in vus.get(k, []):
            if x["ci"] < co and ci < x["co"]:
                a, b = sorted([str(x["id"]), str(r.get("id"))])
                pb.append({"cle": f"doublon-{a}-{b}", "texte": f"⚠️ DOUBLON dans Amenitiz : {(r.get('nom') or '?').strip()} est enregistré 2 fois sur les mêmes nuits (réf. {a} et {b}). Il faut annuler celle en trop."})
        vus.setdefault(k, []).append({"id": r.get("id"), "ci": ci, "co": co})
    return pb

def jobs():
    e = lire(chemin("etat.json"), {}); robot = lire(chemin("robot.json"), {})
    cl = [{"cle": "claude-" + str(o["id"]), "ref": str(o.get("ref")), "chambre": str(o.get("chambre")), "qui": "ordre de Claude", "avant": "?"}
          for o in ordres_claude() if o.get("type") == "ligne"]
    return [o for o in cl + e.get("ordres", []) if not (robot.get(o["cle"]) or {}).get("ok") and (robot.get(o["cle"]) or {}).get("essais", 0) < 3]

def resultat(cle, ok, info):
    robot = lire(chemin("robot.json"), {})
    robot[cle] = {"ok": bool(ok), "info": str(info)[:300], "quand": time.strftime("%d/%m/%Y %H:%M"), "essais": (robot.get(cle) or {}).get("essais", 0) + (0 if ok else 1)}
    ecrire(chemin("robot.json"), dict(list(robot.items())[-3000:]))

def problemes():
    """Pour le controle du Coeur (e-mail a Ivo) : rien recu de Pamiers depuis 15 min, aucune chambre, robot en echec."""
    e = lire(chemin("etat.json"), {})
    pb = list(e.get("problemes", []))
    h = datetime.now().hour
    if 7 <= h < 23 and (not e.get("recu") or time.time() - e["recu"] > 15 * 60):
        pb.append({"cle": f"chambres-muet-{date.today()}", "texte": "🛏️ Attribution des chambres : l'ordinateur de Pamiers n'a rien envoyé au Cœur depuis plus de 15 minutes (éteint, ou page Accueil arrêtée)."})
    rc = lire("/data/pec/robots-contact.json", {})
    if 7 <= h < 23 and time.time() - rc.get("Pamiers", 0) > 20 * 60:
        pb.append({"cle": f"robot-pamiers-{date.today()}", "texte": "🤖 Le robot Amenitiz de Pamiers (extension Chrome) ne passe plus depuis 20 minutes : Chrome fermé, ou plus connecté à Amenitiz."})
    return pb

def etat_ordres():
    """Pour /sante : resultat de chaque ordre de Claude (sans nom de client)."""
    robot = lire(chemin("robot.json"), {}); faits = lire(chemin("ordres-faits.json"), {})
    out = {}
    for o in ordres_claude():
        x = robot.get("claude-" + str(o["id"])) or faits.get(o["id"])
        # 23/12/2026 : ces ordres ne passent pas par ce robot (depart -> pec.departs_claude ; occupee -> lu a chaque passage ; codes -> robot des codes)
        if not x and o.get("type") in ("depart", "occupee", None):
            out[o["id"]] = {"type": o.get("type"), "fait": None, "info": {"depart": "voir pec.departs_claude", "occupee": "pris en compte a chaque attribution"}.get(o.get("type"), "ordre du robot des codes"), "quand": None}
            continue
        out[o["id"]] = {"type": o.get("type"), "fait": bool(x and x.get("ok")), "info": (x or {}).get("info", "en attente")[:80], "quand": (x or {}).get("quand")}
    return out
