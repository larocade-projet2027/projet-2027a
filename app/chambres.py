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

# ----- Plusieurs chambres dans UNE reservation (Ivo, 28/12/2026 : « le client reserve 2, 3, 4 ou 5 chambres et le Coeur n'en donne qu'une ») -----
# Amenitiz ecrit « 1 x 1. Chambre Premium, 1 x 2. Chambres Supérieures » : avant, seul le premier « 1 x » etait lu.
def types_demandes(chambres):
    """Un type par chambre reservee : « 1 x Premium, 2 x Superieure » -> [Premium, Superieure, Superieure]."""
    out = []
    for n, t in re.findall(r"(\d+)\s*x\s+(.+?)\s*(?=,\s*\d+\s*x\s|$)", (chambres or "").strip()): out += [t] * min(int(n), 31)
    return out or [(chambres or "").strip()]
def repartir(types, nums):
    """Associe les numeros deja donnes aux types reserves -> [numero ou None, ...] dans l'ordre des types."""
    pose = [None] * len(types); reste = list(nums)
    def tour(va):
        for i, t in enumerate(types):
            if pose[i] is None:
                n = next((n for n in reste if va(chaine_pour(t), n)), None)
                if n is not None: pose[i] = n; reste.remove(n)
    tour(lambda c, n: bool(c) and n in c[0])                     # le bon type
    tour(lambda c, n: bool(c) and any(n in g for g in c))        # chambre plus grande
    tour(lambda c, n: True)                                      # ce qu'Ivo a decide a la main
    return pose
def avec_chambres(texte, ajout):
    """« 143 (attribuée…) » + [150] -> « 143 + 150 (attribuée…) ». Code de porte ecrit : la nouvelle chambre va a la fin (ce code n'est pas le sien)."""
    texte = (texte or "").strip(); plus = " + ".join(map(str, ajout))
    if re.search(r"(?i)\bcodes?\b|(?<!\d)\d{4}\s?v(?![a-z])", texte): return f"{texte} + {plus}"
    m = re.match(r"\d{3}(?!\d|[.,]\d)(?:\s*(?:\+|,|/|&|et)\s*\d{3}(?!\d|[.,]\d))*", texte)
    return f"{m[0]} + {plus}{texte[m.end():]}" if m and numeros(m[0]) else f"{texte} + {plus}"

# ----- Prolongation = MEME chambre (Ivo, 24/12/2026 : « on ne va pas les demenager ») -----
def _active(r): return "_ci" in r and not re.search(r"cancel|annul", (r.get("statut") or "").lower())
def _nums(r): return numeros(r.get("commentaire", "")) or numeros(r.get("chNum", ""))
def precedent(r, resas):
    """Sejour du meme client (1 chambre) qui finit le jour ou celui-ci commence."""
    k = _nom_cle(r)
    if len(k) < 3: return None
    for x in resas:
        if x is not r and str(x.get("id")) != str(r.get("id")) and _active(x) and x["_co"] == r["_ci"] and x["_ci"] < x["_co"] and _nom_cle(x) == k and len(_nums(x)) == 1: return x
    return None
def pris_ce_soir(n, r, resas):
    """Un AUTRE client dort-il deja dans la chambre n la premiere nuit de ce sejour ?"""
    return any(x is not r and _active(x) and n in _nums(x) and x["_ci"] <= r["_ci"] < x["_co"] and _nom_cle(x) != _nom_cle(r) for x in resas)
def chambre_prolongation(nom, prenom, arrivee, jours=1):
    """Pour pec.py : chambre ou dort deja cette personne si elle est prolongee (sejour fini le jour de l'arrivee, ou la veille), sinon None."""
    mots = lambda t: set(re.findall(r"[a-z]{2,}", _n(t))) - {"mme", "mr", "mlle", "madame", "monsieur"}
    a, b = mots(nom), mots(prenom)
    if not a: return None
    sej = lire(chemin("sejours.json"), [])
    for x in sorted(sej, key=lambda x: x["co"], reverse=True):
        co = jour(x["co"]); k = set(x["cle"].split())
        if not co or not 0 <= (arrivee - co).days <= jours or len(x["n"]) != 1 or not a <= k: continue
        if b and k - a and not b & (k - a): continue  # meme nom de famille, autre prenom
        n = x["n"][0]
        if any(y is not x and n in y["n"] and y["cle"] != x["cle"] and jour(y["ci"]) <= arrivee < jour(y["co"]) for y in sej): continue
        return n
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
    # 01/01/2027 : reservations SANS numero de chambre (type et dates, aucun nom) : autant de chambres en moins sur notre site (vente_directe.py)
    try: sans = [[t, r["_ci"].isoformat(), r["_co"].isoformat()] for r in resas if _active(r) and r["_co"] >= auj for t, n in zip(types_demandes(r.get("chambres")), repartir(types_demandes(r.get("chambres")), _nums(r))) if n is None]
    except Exception: sans = [["?", auj.isoformat(), (auj + timedelta(days=730)).isoformat()]]   # au moindre doute, on vend moins
    ecrire(chemin("sans-numero.json"), sans)
    # 21/12/2026 : liste minimale (ref, dates, chambres ; aucun nom) pour les ordres « depart » de Claude (pec.py)
    ecrire(chemin("resas-min.json"), [{"id": str(r.get("id")), "ci": r["_ci"].isoformat(), "co": r["_co"].isoformat(),
                                       "n": numeros(r.get("commentaire", "")) + numeros(r.get("chNum", ""))} for r in resas if "_ci" in r and r["_co"] >= auj - timedelta(days=3)])
    libre = lambda n, ci, co: not any(x == n and ci < b and a < co for x, a, b in occ)
    # 24/12/2026 : sejours avec le nom (fichier prive du serveur), pour garder la meme chambre en cas de prolongation (pec.py)
    ecrire(chemin("sejours.json"), [{"cle": _nom_cle(r), "ci": r["_ci"].isoformat(), "co": r["_co"].isoformat(), "n": _nums(r)}
                                    for r in resas if _active(r) and r["_co"] >= auj - timedelta(days=3) and _nom_cle(r)])
    ecrits, ordres, pb = [], [], []
    def choisir(r, types, pose, plan):
        """Complete « pose » : une chambre libre pour chaque type reserve ; None s'il n'y en a plus."""
        pose = list(pose)
        # les types les moins souples d'abord (une Triple ne doit pas etre prise par une Superieure de la meme reservation)
        for i in sorted([i for i, n in enumerate(pose) if n is None], key=lambda i: len(chaine_pour(types[i]) or [])):
            choix = None
            for g in chaine_pour(types[i]) or [[n for n in plan]]:
                cands = [n for n in g if n not in pose and libre(n, r["_ci"], r["_co"])]
                if cands:
                    choix = cands[0] if g is PREM else sorted(cands, key=lambda n: (usure.get(n, date(2000, 1, 1)), g.index(n)))[0]; break
            if choix: pose[i] = choix; occ.append((choix, r["_ci"], r["_co"]))
        return pose
    # Le client prolonge garde sa chambre : un client PAS ENCORE ARRIVE prevu dans cette chambre est mis ailleurs.
    for r in [r for r in resas if _active(r) and r["_co"] > auj]:
        p = precedent(r, resas); n = _nums(r)
        if not p or len(n) != 1 or _nums(p) != n: continue
        for x in resas:
            if x is r or not _active(x) or x["_ci"] <= max(auj, r["_ci"]) or not (x["_ci"] < r["_co"] and r["_ci"] < x["_co"]): continue
            nx = numeros(x.get("commentaire", ""))
            if n[0] not in nx or _nom_cle(x) == _nom_cle(r) or any(e["id"] == x["id"] for e in ecrits): continue
            nomx = (x.get("nom") or x.get("entreprise") or "?").strip(); choix = None
            tx = types_demandes(x.get("chambres", "")); px = repartir(tx, nx)
            for g in chaine_pour(tx[px.index(n[0])] if n[0] in px else tx[0]) or []:
                cands = [c for c in g if c != n[0] and libre(c, x["_ci"], x["_co"])]
                if cands: choix = sorted(cands, key=lambda c: (usure.get(c, date(2000, 1, 1)), g.index(c)))[0]; break
            if not choix:
                pb.append({"cle": f"prolonge-{x['id']}-{n[0]}", "texte": f"🛏️ La chambre {n[0]} est gardée pour un client prolongé, mais {nomx} y est prévu ({x['_ci']:%d/%m}-{x['_co']:%d/%m}) et aucune autre chambre n'est libre : à régler à la main."}); continue
            occ.append((choix, x["_ci"], x["_co"]))
            x["commentaire"] = re.sub(rf"(?<!\d){n[0]}(?!\d)", str(choix), x["commentaire"], count=1)
            ecrits.append({"id": x["id"], "texte": x["commentaire"], "nom": nomx, "force": True})
            dep = lire(chemin("deplacements.json"), {})
            dep[f"deplace-{x['id']}-{n[0]}"] = {"t": time.time(), "texte": f"🛏️ La {n[0]} reste au client prolongé. {nomx} ({x['_ci']:%d/%m}-{x['_co']:%d/%m}), pas encore arrivé, passe dans la {choix}."}
            ecrire(chemin("deplacements.json"), dict(list(dep.items())[-100:]))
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
            # 24/12/2026 (Ivo) : prolongation -> meme chambre, on ne demenage pas le client
            p = precedent(r, resas) if len(types_demandes(r.get("chambres"))) == 1 and _active(r) else None
            if p and not pris_ce_soir(_nums(p)[0], r, resas):
                n = _nums(p)[0]; occ.append((n, r["_ci"], r["_co"]))
                ecrits.append({"id": r["id"], "texte": f"{n} (prolongation, même chambre) {r.get('commentaire') or ''}".strip(), "nom": nom}); continue
            types = types_demandes(r.get("chambres")); chaines = [chaine_pour(t) for t in types]
            if not any(chaines) and plan:  # type sans regle (low cost...) : on garde la chambre du planning seulement si elle est libre chez nous
                if all(libre(n, r["_ci"], r["_co"]) for n in plan):
                    occ.extend(a_moi)
                    ecrits.append({"id": r["id"], "texte": (" + ".join(map(str, plan)) + " (planning Amenitiz) " + (r.get("commentaire") or "")).strip(), "nom": nom}); continue
                pb.append({"cle": f"plan-occupe-{r['id']}", "texte": f"🛏️ {nom} ({r['_ci']:%d/%m}-{r['_co']:%d/%m}) : Amenitiz l'a mis en {', '.join(map(str, plan))}, mais cette chambre est occupée sur notre page. À régler à la main."}); continue
            if not any(chaines): continue
            pris = choisir(r, types, [None] * len(types), plan)
            if None in pris:
                occ.extend(x for x in a_moi if x not in occ)
                eu = [n for n in pris if n]
                pb.append({"cle": f"aucune-{r['id']}", "texte": f"🛏️ Aucune chambre libre pour {nom} ({r['_ci']:%d/%m}-{r['_co']:%d/%m}, {r.get('chambres')}) : à régler à la main." if not eu else
                           f"🛏️ {nom} ({r['_ci']:%d/%m}-{r['_co']:%d/%m}) a réservé {len(types)} chambres ({r.get('chambres')}) : {', '.join(map(str, eu))} donnée(s), il en manque {pris.count(None)}, plus rien de libre. À régler à la main."})
                if not eu: continue
                nums = eu
            else: nums = pris
            ecrits.append({"id": r["id"], "texte": (" + ".join(map(str, nums)) + " (attribuée" + ("s" if len(nums) > 1 else "") + " par le Cœur) " + (r.get("commentaire") or "")).strip(), "nom": nom})
            r["commentaire"] = ecrits[-1]["texte"]
            if None in pris: continue
        elif _active(r) and len(nums) < len(types_demandes(r.get("chambres"))):
            # 28/12/2026 : il manque des chambres. Client pas encore arrive -> le Coeur complete (une fois) ; deja la, ou enleve a la main -> on previent Ivo.
            types = types_demandes(r.get("chambres")); faits = lire(chemin("completes.json"), {}); k = f"{r['id']}-{len(types)}"
            manque = len(types) - len(nums); plan = [n for n in numeros(r.get("chNum", "")) if n not in nums]
            pris = None
            if r["_ci"] >= auj and k not in faits:
                for n in plan:
                    if (n, r["_ci"], r["_co"]) in occ: occ.remove((n, r["_ci"], r["_co"]))
                pose = repartir(types, nums); pris = choisir(r, types, pose, plan)
                ajout = [n for n, avant in zip(pris, pose) if n and not avant]
                if ajout:
                    r["commentaire"] = avec_chambres(r["commentaire"], ajout); nums = nums + ajout; manque -= len(ajout)
                    ecrits.append({"id": r["id"], "texte": r["commentaire"], "nom": nom, "force": True})
                if not manque: faits[k] = datetime.now().isoformat(timespec="minutes"); ecrire(chemin("completes.json"), dict(list(faits.items())[-1000:]))
            if manque:
                pb.append({"cle": f"manque-{r['id']}-{len(nums)}", "texte": f"🛏️ {nom} ({r['_ci']:%d/%m}-{r['_co']:%d/%m}) a réservé {len(types)} chambres ({r.get('chambres')}), mais notre page n'en montre que {len(nums)} ({', '.join(map(str, nums))}). À vérifier."}); continue
        # Planning Amenitiz : chaque chambre de la reservation doit etre sur la ligne de sa vraie chambre
        plan = numeros(r.get("chNum", "")); types = types_demandes(r.get("chambres"))
        if len(nums) == 1 and plan != nums and len(types) == 1:
            ordres.append({"cle": f"ligne-{r['id']}-{nums[0]}", "ref": str(r["id"]), "chambre": str(nums[0]), "qui": nom, "avant": ",".join(map(str, plan)) or "aucune"})
        elif len(types) > 1 and len(nums) == len(types) and set(plan) != set(nums):
            ordres.append({"cle": f"ligne-{r['id']}-" + "-".join(map(str, sorted(nums))), "ref": str(r["id"]), "chambre": " + ".join(map(str, nums)), "qui": nom, "avant": ",".join(map(str, plan)) or "aucune",
                           "lignes": [{"type": t, "chambre": str(n)} for t, n in zip(types, repartir(types, nums))]})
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
    ecrire(chemin("etat.json"), {"recu": time.time(), "quand": datetime.now().strftime("%d/%m/%Y %H:%M"), "nb": len(resas), "ordres": ordres, "problemes": pb, "ecrits": ecrits, "multi": etat_multi(resas)})
    faits = lire(chemin("ordres-faits.json"), {})
    ecr = [dict({"id": e["id"], "texte": e["texte"]}, **({"force": True} if e.get("force") else {})) for e in ecrits]
    par_id = {str(r.get("id")): r for r in resas}
    for o in ordres_claude():
        if o.get("type") == "commentaire" and o["id"] not in faits:
            r = par_id.get(str(o.get("ref"))) or {}
            txt = str(o.get("texte", ""))[:2000]
            if o.get("remplace"):   # 02/01/2027 : change seulement le numero de chambre et garde le reste du commentaire
                if not r: continue   # reservation pas dans cet envoi : au prochain
                txt = (re.sub(rf"(?<!\d){o['remplace']}(?!\d)", str(o["par"]), r.get("commentaire") or "") + " // " + txt).strip(" /")
                if int(o["par"]) not in numeros(txt): txt = f"{o['par']} // {txt}"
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

def etat_multi(resas):
    """Pour /sante (aucune donnee client) : reservations de plusieurs chambres, presentes ou a venir."""
    m = [(len(types_demandes(r.get("chambres"))), len(numeros(r.get("commentaire", "")))) for r in resas if _active(r) and r["_co"] > date.today()]
    m = [x for x in m if x[0] > 1]
    return {"reservations": len(m), "completes": sum(b >= a for a, b in m), "chambres_manquantes": sum(max(0, a - b) for a, b in m)}

def jobs(multi=False):
    e = lire(chemin("etat.json"), {}); robot = lire(chemin("robot.json"), {})
    cl = [{"cle": "claude-" + str(o["id"]), "ref": str(o.get("ref")), "chambre": str(o.get("chambre")), "qui": "ordre de Claude", "avant": "?"}
          for o in ordres_claude() if o.get("type") == "ligne"]
    # « lignes » (plusieurs chambres) : seulement pour l'extension 3.15 ou plus, l'ancienne ne sait pas le faire
    return [o for o in cl + e.get("ordres", []) if (multi or not o.get("lignes")) and not (robot.get(o["cle"]) or {}).get("ok") and (robot.get(o["cle"]) or {}).get("essais", 0) < 3]

def resultat(cle, ok, info):
    robot = lire(chemin("robot.json"), {})
    robot[cle] = {"ok": bool(ok), "info": str(info)[:300], "quand": time.strftime("%d/%m/%Y %H:%M"), "essais": (robot.get(cle) or {}).get("essais", 0) + (0 if ok else 1)}
    ecrire(chemin("robot.json"), dict(list(robot.items())[-3000:]))

def problemes():
    """Pour le controle du Coeur (e-mail a Ivo) : rien recu de Pamiers depuis 15 min, aucune chambre, robot en echec."""
    e = lire(chemin("etat.json"), {})
    pb = list(e.get("problemes", []))
    pb += [{"cle": k, "texte": v["texte"]} for k, v in lire(chemin("deplacements.json"), {}).items() if time.time() - v.get("t", 0) < 86400]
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
