# Projet 2027 - Le Coeur controle LUI-MEME les factures des clients de La Rocade (Ivo, 28/12/2026 : « le Coeur se controle lui-meme, pas toi »).
# Les factures sont faites par l'ordinateur de Pamiers (vosfactures.ps1) a partir de 14 h, des que la chambre est dans le commentaire.
# Toutes les 5 min : de 13 h 30 a 14 h, le Coeur verifie que chaque arrivee du jour est prete a etre facturee ;
# a partir de 14 h, il recalcule chaque facture avec les regles d'Ivo et la compare a celle qui est VRAIMENT dans VosFactures.
# Facture absente -> il la redemande a Pamiers tout seul (une fois). Toujours absente ou fausse -> Ivo est prevenu (une fois par probleme, puis quand c'est regle).
# Une facture deja faite n'est JAMAIS changee par le Coeur. Aucune donnee client dans /sante ni dans ce depot.
import json, os, re, time
from datetime import date, datetime, timedelta
import chambres as C

DATA = "/data/factures-controle"
DEPT = "1130838"        # Hotel La Rocade dans VosFactures
PDJ, TAXE = 9.90, 0.78
OUVRE = 14              # Pamiers fait les factures a partir de 14 h
ATTENTE = 10 * 60       # un ecart doit durer 10 min avant de prevenir (Pamiers met la facture a jour tout seul en 1 a 2 min)
REFAIRE = 25 * 60       # facture redemandee : on laisse 25 min avant de prevenir

def ch(n): return os.path.join(DATA, n)
def lire(n, d): return C.lire(ch(n), d)
def ecrire(n, v): C.ecrire(ch(n), v); os.chmod(ch(n), 0o600)
def eur(v): return f"{v:.2f} €".replace(".", ",")
def nb(v):
    try: return round(float(str(v if v is not None else 0).replace(",", ".").replace(" ", "") or 0), 2)
    except Exception: return 0.0

def garder(f):
    """Appele a chaque envoi de Pamiers : arrivees du jour avec leurs montants (« fact », attribution.ps1)."""
    auj = date.today().isoformat()
    l = [r for r in f.get("resas", []) if isinstance(r, dict) and str(r.get("ci", ""))[:10] == auj and isinstance(r.get("fact"), dict)]
    ecrire("arrivees.json", {"recu": time.time(), "avec_montants": bool(f.get("montants")), "resas": [{k: r.get(k) for k in ("id", "nom", "entreprise", "ci", "co", "chambres", "commentaire", "statut", "source", "fact")} for r in l]})

# ----- Regles d'Ivo : ce que la facture doit dire (memes regles que vosfactures.ps1) -----
def est_se(t): t = C._n(t); return bool(re.search(r"\bse\b|soir[e]*e?s?\s*-?\s*etape", t))
def agoda_paye(t): return bool(re.search(r"\bpaye?e?\s+(?:par\s+)?agoda", C._n(t)))
def supplements(t, nums):
    tot = 0.0
    for m in re.findall(r"\+\s*(\d{1,3}(?:[.,]\d{1,2})?)(?!\d)(?!\s*(?:pdj|pd|petit|x\b|nuit|pers|jour|chambre))", C._n(t)):
        if m not in [str(n) for n in nums]: tot += nb(m)
    return round(tot, 2)
def nb_pdj(t, nuits):
    t = C._n(t); m = re.search(r"(\d+)\s*(?:pdj|pd|petits?[ -]?dej\w*)\b", t)
    q = int(m[1]) if m else 1 if re.search(r"\b(?:pdj|pd|petits?[ -]?dej\w*)\b", t) else 0
    if q and re.search(r"tous les jours|chaque jour|\btlj\b", t): q *= max(1, nuits)
    elif q:
        j = re.search(r"(\d+)\s*jours?\b", t); q *= int(j[1]) if j else 1
    return q
def attendu(r):
    """Montants que la facture doit avoir : {chambre, pdj, taxe, paye, se, nums, nuits}."""
    f = r["fact"]; com = r.get("commentaire") or ""; ci, co = C.jour(r["ci"]), C.jour(r["co"])
    nuits = max(1, (co - ci).days); nums = C.numeros(com); n_ch = len(C.types_demandes(r.get("chambres")))
    taxe, cham, amz = nb(f.get("taxe")), nb(f.get("chTtc")), f.get("comAmz") or ""
    paye = max(0.0, round(nb(f.get("total")) - nb(f.get("du")), 2))
    if agoda_paye(com): paye = max(paye, cham)
    if est_se(com) or est_se(amz):
        pers = max(1, round(round(taxe / TAXE) / nuits)); prix = 104.90 if ci >= date(2027, 1, 1) else 103.90
        sup = supplements(com, nums) + (supplements(amz, nums) if C._n(amz) != C._n(com) else 0)
        return {"se": True, "chambre": round(nuits * (n_ch * prix + max(0, pers - n_ch) * 40) + sup, 2), "pdj": 0.0, "taxe": taxe, "paye": paye, "nums": nums, "nuits": nuits}
    m = re.search(r"prix\s*(?:de\s*la\s*)?(?:chambre|ch)\s*:?\s*(\d{2,3}(?:[.,]\d{1,2})?)", C._n(com))
    if m: cham = round(nb(m[1]) * nuits * n_ch, 2)
    if nb(f.get("exTtc")) > 0 and "dejeuner" in C._n(f.get("extras")): pdj = nb(f.get("exTtc"))
    else:
        q = nb_pdj(com, nuits); pdj = round((round(taxe / TAXE) or q) * PDJ, 2) if q else 0.0
    return {"se": False, "chambre": cham, "pdj": pdj, "taxe": taxe, "paye": paye, "nums": nums, "nuits": nuits}

def a_facturer(r):
    if re.search(r"cancel|annul", (r.get("statut") or "").lower()): return False
    t = " ".join(str(x or "") for x in (r.get("nom"), r.get("entreprise"), r.get("commentaire"), (r.get("fact") or {}).get("comAmz")))
    if re.search(r"\bpaye\s+site\b", C._n(t)): return False   # 01/01/2027 : payee sur notre site, facture MASEHO faite par le Coeur (vente_directe.py)
    return not C.organisme_social(t) and "sandra" not in C._n(t)

# ----- Avant 14 h : tout est-il pret ? -----
def pret(r):
    """[(cle, texte)] : ce qui empecherait une bonne facture."""
    a = attendu(r); f = r["fact"]; pb = []
    if not a["nums"]: pb.append(("numero", "pas de numéro de chambre dans le commentaire : la facture ne peut pas sortir. Écrivez le numéro sur la page Accueil."))
    if a["chambre"] <= 0: pb.append(("prix", "le prix de la chambre est à 0 dans Amenitiz."))
    if a["taxe"] <= 0: pb.append(("taxe", "il n'y a pas de taxe de séjour dans Amenitiz : elle ne sera pas sur la facture."))
    ex = nb(f.get("exTtc"))
    if ex > 0 and "dejeuner" not in C._n(f.get("extras")) and not a["se"]: pb.append(("extra", f"un extra Amenitiz de {eur(ex)} ne sera pas mis tout seul sur la facture : à ajouter dans VosFactures."))
    return pb

# ----- Apres 14 h : la vraie facture est-elle juste ? -----
def ecarts(r, f):
    a = attendu(r); pb = []; s = {"chambre": 0.0, "pdj": 0.0, "taxe": 0.0, "resto": 0.0}
    for p in f.get("positions") or []:
        n = C._n(p.get("name")); k = "taxe" if "taxe de sejour" in n else "pdj" if "dejeuner" in n else "resto" if re.match(r"repas|boisson", n) else "chambre"
        s[k] = round(s[k] + nb(p.get("total_price_gross")), 2)
    for k, nom in (("chambre", "la Soirée étape" if a["se"] else "la chambre" if len(a["nums"]) < 2 else "les chambres"), ("pdj", "le petit déjeuner"), ("taxe", "la taxe de séjour")):
        if abs(s[k] - a[k]) > 0.02: pb.append((k, f"{nom} : {eur(s[k])} sur la facture, {eur(a[k])} attendu."))
    txt = " ".join([str(f.get("description") or "")] + [str(p.get("description") or "") for p in f.get("positions") or []])
    if a["taxe"] <= 0 and s["taxe"] <= 0: pb.append(("taxe0", "il n'y a pas de taxe de séjour sur la facture."))
    manque = [str(n) for n in a["nums"] if not re.search(rf"(?<!\d){n}(?!\d)", txt)]
    if manque: pb.append(("numeros", f"la chambre {' et la '.join(manque)} n'est pas écrite sur la facture."))
    tot = nb(f.get("price_gross")); paye = nb(f.get("paid"))
    if abs(tot - round(sum(s.values()), 2)) > 0.02: pb.append(("total", f"le total ({eur(tot)}) n'est pas la somme des lignes ({eur(sum(s.values()))})."))
    veut = min(a["paye"], tot)
    if f.get("status") == "paid": paye = max(paye, tot)
    if paye < veut - 0.02: pb.append(("paye", f"la facture demande {eur(tot - paye)} au client, alors qu'il ne doit que {eur(tot - veut)} (le reste est déjà payé)."))
    return pb

def trouver(r, factures):
    """Facture de cette reservation : d'abord le numero donne par Pamiers, sinon meme arrivee et meme nom."""
    i = str((r.get("fact") or {}).get("factureId") or "")
    for f in factures:
        if i and str(f.get("id")) == i: return f
    noms = {C._n(x).strip() for x in (r.get("nom"), r.get("entreprise")) if x and x.strip()}
    return next((f for f in factures if str(f.get("sell_date"))[:10] == r["ci"][:10] and C._n(f.get("buyer_name")).strip() in noms), None)
def en_double(r, factures):
    noms = {C._n(x).strip() for x in (r.get("nom"), r.get("entreprise")) if x and x.strip()}
    nums = C.numeros(r.get("commentaire") or "")
    return [f for f in factures if str(f.get("sell_date"))[:10] == r["ci"][:10] and C._n(f.get("buyer_name")).strip() in noms and set(C.numeros(str(f.get("description") or ""))) & set(nums)]

def controler(resas, factures, detail, maint, redemander):
    """-> (problemes [(cle, texte, delai)], compte). factures : liste VosFactures ; detail(id) : la facture entiere."""
    pb = []; n = {"a_facturer": 0, "justes": 0, "absentes": 0, "a_revoir": 0}
    for r in resas:
        if not a_facturer(r): continue
        n["a_facturer"] += 1
        qui = (r.get("entreprise") or r.get("nom") or "?").strip(); nums = C.numeros(r.get("commentaire") or "")
        qui += f" (chambre {' + '.join(map(str, nums))})" if nums else ""
        f = trouver(r, factures)
        if not f:
            n["absentes"] += 1; avant = pret(r)
            pb += [(f"{r['id']}-{k}", f"{qui} : {t}", 0) for k, t in avant]
            if maint.hour >= OUVRE and nums:
                if (r.get("fact") or {}).get("manuel"): continue   # facture enlevee ou remplacee a la main
                if (maint.hour, maint.minute) >= (OUVRE, 10): redemander(r["id"])
                pb.append((f"{r['id']}-absente", f"{qui} : la facture n'est toujours pas dans VosFactures. Regardez si Chrome est connecté à VosFactures sur l'ordinateur de Pamiers.", REFAIRE))
            continue
        e = ecarts(r, detail(f["id"]))
        d = en_double(r, factures)
        if len(d) > 1: e.append(("double", "il y a 2 factures pour ce séjour : " + " et ".join(str(x.get("number")) for x in d) + "."))
        n["a_revoir" if e else "justes"] += 1
        pb += [(f"{r['id']}-{k}", f"{qui}, facture {f.get('number')} : {t}", ATTENTE) for k, t in e]
    return pb, n

def tache(r, mode, envoyer_mail, pour_ivo, maint=None):
    import app as A
    maint = maint or datetime.now(); jour = maint.date().isoformat()
    d = lire("arrivees.json", {}); resas = [x for x in d.get("resas", []) if str(x.get("ci", ""))[:10] == jour]
    st = lire("etat.json", {})
    if st.get("jour") != jour: st = {"jour": jour, "vus": {}, "redemandees": []}
    if not d.get("avec_montants"): return "En attente de la nouvelle version du programme de Pamiers (montants des réservations)."
    muet = time.time() - d.get("recu", 0) > 20 * 60
    if muet: pb, n = [("pamiers", "l'ordinateur de Pamiers n'envoie plus rien au Cœur : les factures ne peuvent pas sortir. Vérifiez qu'il est allumé avec Windows ouvert.", ATTENTE)], st.get("compte", {})
    else:
        try:
            lot = [f for f in A.factures_recentes(3) if f.get("kind") == "vat" and str(f.get("department_id")) == DEPT] if any(a_facturer(x) for x in resas) else []
            def redemander(i):
                if i in st["redemandees"]: return
                import restaurant as R
                with R.VERROU: q = R.lire(R.chemin("vf_forcer.json"), []); R.ecrire(R.chemin("vf_forcer.json"), q + [i])
                st["redemandees"].append(i)
            pb, n = controler(resas, lot, lambda i: A.vf(f"invoices/{i}.json"), maint, redemander)
            st["pannes"] = 0
        except Exception as x:   # VosFactures refuse parfois au hasard : on reessaie dans 5 min, Ivo prevenu apres 30 min
            st["pannes"] = st.get("pannes", 0) + 1
            if st["pannes"] < 6: ecrire("etat.json", st); return f"VosFactures ne répond pas au Cœur ({str(x)[:80]}) : nouvel essai dans 5 minutes"
            pb, n = [("vosfactures", "VosFactures ne répond plus au Cœur depuis 30 minutes : les factures du jour ne sont pas contrôlées.", 0)], st.get("compte", {})
    vus, t = st["vus"], time.time(); la = {k for k, _, _ in pb}; nouveaux, regles = [], []
    for k, txt, delai in pb:
        v = vus.setdefault(k, {"depuis": t}); v["texte"] = txt
        if not v.get("dit") and t - v["depuis"] >= delai: nouveaux.append(k)
    for k in [k for k in vus if k not in la]:
        if vus[k].get("dit"): regles.append(k)
        else: vus.pop(k)
    if nouveaux or regles:
        l = (["À regarder :", ""] + ["- " + vus[k]["texte"] for k in nouveaux] + [""] if nouveaux else []) + (["Réglé :", ""] + ["- " + vus[k]["texte"] for k in regles] + [""] if regles else [])
        envoyer_mail(r, pour_ivo, f"⚠️ Factures La Rocade : {len(nouveaux)} point(s) à regarder" if nouveaux else "✅ Factures La Rocade : c'est réglé",
                     "Bonjour Ivo,\n\nLe Cœur a contrôlé les factures du jour.\n\n" + "\n".join(l) + "\nLe Cœur")
        for k in nouveaux: vus[k]["dit"] = maint.strftime("%H:%M")
        for k in regles: vus.pop(k)
    st.update(compte=n, quand=maint.strftime("%d/%m/%Y %H:%M"), problemes=len(pb)); ecrire("etat.json", st)
    if muet: return "⚠️ Pamiers n'envoie plus rien"
    if st.get("pannes"): return "⚠️ VosFactures ne répond plus"
    return f"{'⚠️' if pb else '✅'} {n['a_facturer']} client(s) à facturer aujourd'hui : {n['justes']} facture(s) contrôlée(s) et juste(s), {n['absentes']} pas encore sortie(s), {n['a_revoir']} à revoir" + (f" ; {len(pb)} point(s)" if pb else "")

def etat():
    """Pour /sante : aucun nom, aucun montant."""
    s = lire("etat.json", {}); d = lire("arrivees.json", {})
    return {"quand": s.get("quand"), "compte": s.get("compte"), "points": sorted(k.split("-", 1)[-1] for k in s.get("vus", {})), "redemandees": len(s.get("redemandees", [])), "pamiers_pret": bool(d.get("avec_montants"))}
