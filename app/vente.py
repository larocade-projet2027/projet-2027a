# Projet 2027 - « Mes prix » (29/12/2026, demande d'Ivo) : notre petit programme a la place d'Amenitiz, tout sur UNE page (/gerer, code a 6 chiffres).
# Prix, chambres ouvertes ou fermees, majoration Booking / Expedia / Agoda, promotions a duree limitee affichees sur le nouveau site.
# Etape actuelle : agit SEULEMENT sur le site d'essai. Rien n'est envoye a Amenitiz ni aux plateformes (il manque la passerelle et le paiement).
# Compte a rebours toujours vrai : l'heure de fin vient du serveur, et le site dit si l'offre revient les autres jours (jamais de fausse urgence).
import copy, json, math, os, threading, time
from datetime import date, datetime, timedelta
DOSSIER = "/data/vente"
OCCUPATION = "/data/chambres/occupation.json"
V = threading.RLock(); ETAT = {}
MINI, MAXI, LOIN = 40, 400, 730  # + 18 % partout (Ivo, 29/12/2026) : couvre une commission de 15 % (1 / 0,85). Un prix en dehors est refuse (faute de frappe) ; 2 ans au plus
TYPES = [  # id, nom, hiver (15/09 -> 14/06), ete (15/06 -> 14/09), numeros. Bungalows 161-167 : jamais vendus ici.
    ("sup", "Supérieure", 84, 94, [140, 141, 142, 144, 145, 146, 147, 148, 149, 150, 154, 155, 156, 157]),
    ("premium", "Premium", 94, 114, [139, 143]), ("pmr", "Supérieure PMR", 94, 104, [105, 106]), ("triple", "Triple", 94, 104, [101, 102, 103]),
    ("fam4", "Familiale 4 personnes", 104, 114, [104, 153]), ("fam5", "Familiale 5 personnes", 114, 124, [151])]
NOMS = {t[0]: t[1] for t in TYPES}; NUMEROS = {t[0]: t[4] for t in TYPES}
NOMS_SITE = {"fr": {"sup": "Chambre Supérieure", "premium": "Chambre Premium", "pmr": "Chambre Supérieure PMR", "triple": "Chambre Triple", "fam4": "Chambre Familiale", "fam5": "Chambre Familiale 5 personnes"},
             "es": {"sup": "Habitación Superior", "premium": "Habitación Premium", "pmr": "Habitación Superior accesible", "triple": "Habitación Triple", "fam4": "Habitación Familiar", "fam5": "Habitación Familiar 5 personas"},
             "en": {"sup": "Superior Room", "premium": "Premium Room", "pmr": "Accessible Superior Room", "triple": "Triple Room", "fam4": "Family Room", "fam5": "Family Room for 5"}}
CADEAUX = {"pdj": ("Petit-déjeuner offert", "Desayuno de regalo", "Free breakfast"), "repas": ("Repas du soir offert", "Cena de regalo", "Free dinner"), "aperitif": ("Apéritif offert", "Aperitivo de regalo", "Free aperitif")}
SITES = ("Booking", "Expedia", "Agoda")
VIDE = {"prix": {}, "ferme": {}, "hs": {}, "plus": {s: 18 for s in SITES}, "promos": [], "n": 0}
class Refus(Exception): pass

# ---------- Fichier : ecrit d'un coup, avec une copie ; un fichier abime est remplace tout seul par la copie ----------
def f(n): return os.path.join(DOSSIER, n)
def _lire(n):
    with open(f(n)) as h: v = json.load(h)
    if not isinstance(v, dict) or not isinstance(v.get("promos"), list) or not isinstance(v.get("prix"), dict): raise ValueError("fichier abime")
    return {**copy.deepcopy(VIDE), **v}
def _poser(n, v):
    os.makedirs(DOSSIER, exist_ok=True); t = f(n) + ".tmp"
    with open(t, "w") as h: json.dump(v, h, ensure_ascii=False); h.flush(); os.fsync(h.fileno())
    os.replace(t, f(n))
def lire():
    with V:
        try: return _lire("vente.json")
        except FileNotFoundError:
            if not os.path.exists(f("copie.json")): return copy.deepcopy(VIDE)
        except Exception: pass
        v = _lire("copie.json"); _poser("vente.json", v); ETAT["repare"] = time.strftime("%d/%m %H:%M"); return v
def ecrire(v, retour=True):
    with V:
        if retour:
            try:
                with open(f("avant.json")) as h: l = json.load(h)
            except Exception: l = []
            _poser("avant.json", (l + [lire()])[-15:])
        _poser("vente.json", v); _poser("copie.json", v)

# ---------- Prix et chambres ----------
def base(t, j):
    x = next(y for y in TYPES if y[0] == t); return x[3] if (6, 15) <= (j.month, j.day) <= (9, 14) else x[2]
def prix(v, t, j): return v["prix"].get(t, {}).get(j.isoformat(), base(t, j))
def occupees(j):
    """Chambres deja prises cette nuit-la. None si la liste est absente ou vieille : on ne devine pas."""
    try:
        if time.time() - os.path.getmtime(OCCUPATION) > 6 * 3600: return None
        with open(OCCUPATION) as h: return {int(n) for n, a, b in json.load(h) if a <= j.isoformat() < b}
    except Exception: return None
def libres(v, t, j, occ=0):
    occ = occupees(j) if occ == 0 else occ
    if v["ferme"].get(t, {}).get(j.isoformat()): return 0
    return sum(1 for n in NUMEROS[t] if not v["hs"].get(str(n), {}).get(j.isoformat()) and n not in (occ or ()))

def jours(d):
    try: a, b = date.fromisoformat(d.get("du") or ""), date.fromisoformat(d.get("au") or "")
    except ValueError: raise Refus("Choisissez les dates")
    auj = date.today()
    if a < auj: raise Refus("Cette date est déjà passée")
    if b < a: raise Refus("La dernière nuit est avant la première")
    if (b - auj).days > LOIN: raise Refus("Pas plus de 2 ans à l'avance")
    l = [a + timedelta(i) for i in range((b - a).days + 1)]
    if d.get("we"): l = [x for x in l if x.weekday() in (4, 5)]
    if not l: raise Refus("Il n'y a pas de vendredi ni de samedi dans ces dates")
    return l

# ---------- Promotions ----------
def heure(s):
    h, m = str(s).split(":"); h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
    return h, m
def fenetre(p, q):
    """(debut, fin) de la promotion en cours a l'instant q, sinon None. Memes heures = sans interruption."""
    if not p.get("actif"): return None
    h1, h2 = heure(p["h1"]), heure(p["h2"]); a, b = date.fromisoformat(p["du"]), date.fromisoformat(p["au"])
    m = lambda j, h: datetime(j.year, j.month, j.day, *h)
    if h1 == h2:
        x, y = m(a, h1), m(b + timedelta(1), h1); return (x, y) if x <= q < y else None
    for j in (q.date(), q.date() - timedelta(1)):
        if a <= j <= b:
            x, y = m(j, h1), m(j if h2 > h1 else j + timedelta(1), h2)
            if x <= q < y: return x, y
    return None
def prochaine(p, q):
    if not p.get("actif"): return None
    h1 = heure(p["h1"]); a, b = date.fromisoformat(p["du"]), date.fromisoformat(p["au"])
    if h1 == heure(p["h2"]): b = a
    for i in range(LOIN):
        j = max(a, q.date()) + timedelta(i)
        if j > b: return None
        x = datetime(j.year, j.month, j.day, *h1)
        if x > q: return x
    return None

def nouvelle_promo(v, d):
    q = datetime.now(); auj = q.date()
    try: h1, h2 = "%02d:%02d" % heure(d.get("h1")), "%02d:%02d" % heure(d.get("h2"))
    except Exception: raise Refus("Choisissez l'heure de début et l'heure de fin")
    try: a = date.fromisoformat(d.get("promo_du") or auj.isoformat()); nb = int(d.get("nb") or 0)
    except ValueError: raise Refus("Choisissez le jour de départ et le nombre de jours")
    if a < auj: raise Refus("Le jour de départ est déjà passé")
    if not 1 <= nb <= 365: raise Refus("Le nombre de jours doit être entre 1 et 365")
    p = {"h1": h1, "h2": h2, "du": a.isoformat(), "au": (a + timedelta(nb - 1)).isoformat(), "actif": True}
    if d.get("genre") == "prix":
        t = d.get("chambre")
        if t not in NOMS: raise Refus("Choisissez la chambre")
        try: x = int(d.get("prix"))
        except (TypeError, ValueError): raise Refus("Écrivez le prix de la promotion")
        if not MINI <= x <= MAXI: raise Refus(f"Le prix doit être entre {MINI} et {MAXI} €")
        bas = min(prix(v, t, a + timedelta(i)) for i in range(nb))
        if x >= bas: raise Refus(f"Ce n'est pas une promotion : cette chambre est déjà à {bas} €")
        p.update(genre="prix", chambre=t, prix=x)
    elif d.get("genre") == "cadeau":
        c = d.get("cadeau"); texte = " ".join(str(d.get("texte") or "").split())[:60]
        if c not in CADEAUX and not (c == "autre" and len(texte) > 2): raise Refus("Choisissez le cadeau")
        p.update(genre="cadeau", cadeau=c, texte=texte if c == "autre" else "")
    else: raise Refus("Choisissez un prix spécial ou un cadeau")
    if h1 != h2 and not fenetre(p, q) and not prochaine(p, q): raise Refus("Cette heure est déjà passée aujourd'hui : mettez plus de jours")
    if len(v["promos"]) >= 30: raise Refus("Supprimez d'abord d'anciennes promotions")
    v["n"] += 1; p["id"] = v["n"]; v["promos"].insert(0, p)

# ---------- Ce que voit le client ----------
def pour_site(l="fr", q=None):
    q = q or datetime.now(); v = lire(); nuit = q.date(); i = ("fr", "es", "en").index(l); occ = occupees(nuit); out = []
    pr = {t: (prix(v, t, nuit) if libres(v, t, nuit, occ) else None) for t in NOMS}
    for p in v["promos"]:
        w = fenetre(p, q)
        if not w: continue
        x = {"id": p["id"], "reste": max(1, int((w[1] - q).total_seconds())), "revient": p["h1"] != p["h2"] and (w[0].date() < date.fromisoformat(p["au"])), "h1": p["h1"], "h2": p["h2"], "au": p["au"]}
        if p["genre"] == "prix":
            if pr[p["chambre"]] is None or p["prix"] >= pr[p["chambre"]]: continue  # chambre complete ou deja moins chere : on n'annonce rien
            x.update(chambre=p["chambre"], titre=NOMS_SITE[l][p["chambre"]], prix=p["prix"], avant=pr[p["chambre"]])
        else: x["titre"] = p["texte"] if p["cadeau"] == "autre" else CADEAUX[p["cadeau"]][i]
        out.append(x)
    return {"nuit": nuit.isoformat(), "prix": pr, "promos": sorted(out, key=lambda x: ("prix" not in x, x["reste"]))[:3]}

# ---------- Page d'Ivo ----------
def vue(d):
    v = lire(); js = jours(d); q = datetime.now(); lignes = []; occs = {j: occupees(j) for j in js[:62]}
    for t, nom, *_ in TYPES:
        pl = [prix(v, t, j) for j in js]; fe = sum(bool(v["ferme"].get(t, {}).get(j.isoformat())) for j in js)
        nums = [{"n": n, "ferme": sum(bool(v["hs"].get(str(n), {}).get(j.isoformat())) for j in js) == len(js), "pris": any(n in (o or ()) for o in occs.values())} for n in NUMEROS[t]]
        lignes.append({"id": t, "nom": nom, "bas": min(pl), "haut": max(pl), "ouvert": "non" if fe == len(js) else "partie" if fe else "oui",
                       "libres": min(libres(v, t, j, occs[j]) for j in occs), "sur": len(NUMEROS[t]), "nums": nums, "sites": {s: math.ceil(min(pl) * (1 + v["plus"][s] / 100)) for s in SITES}})
    pro = []
    for p in v["promos"]:
        w = fenetre(p, q); s = prochaine(p, q)
        pro.append({**p, "nom": NOMS[p["chambre"]] if p["genre"] == "prix" else p["texte"] or CADEAUX[p["cadeau"]][0], "reste": int((w[1] - q).total_seconds()) if w else 0, "prochaine": s.isoformat() if s and not w else None})
    return {"lignes": lignes, "nuits": len(js), "plus": v["plus"], "promos": pro, "essais": __import__("direct").vue(), "directe": __import__("vente_directe").vue(), "connu": occs[js[0]] is not None, "retour": os.path.exists(f("avant.json")), "auj": date.today().isoformat()}

def action(d):
    quoi = d.get("quoi")
    if quoi in ("vente", "mediateur", "resto"): import vente_directe; return vente_directe.action(d)
    with V:
        v = lire()
        if quoi == "retour":
            try:
                with open(f("avant.json")) as h: l = json.load(h)
            except Exception: l = []
            if not l: raise Refus("Il n'y a rien à annuler")
            ecrire(l.pop(), False)
            if l: _poser("avant.json", l)
            else: os.remove(f("avant.json"))
            return "Dernier changement annulé"
        if quoi in ("prix", "decale", "ouvrir"):
            t = d.get("chambre")
            if t not in NOMS: raise Refus("Chambre inconnue")
            for j in jours(d):
                if quoi == "ouvrir":
                    x = v["ferme"].setdefault(t, {})
                    if d.get("ouvert"): x.pop(j.isoformat(), None)
                    else: x[j.isoformat()] = True
                    continue
                try: x = int(d.get("valeur")) + (prix(v, t, j) if quoi == "decale" else 0)
                except (TypeError, ValueError): raise Refus("Écrivez un prix en euros, sans centimes")
                if not MINI <= x <= MAXI: raise Refus(f"Le prix doit rester entre {MINI} et {MAXI} €")
                v["prix"].setdefault(t, {})[j.isoformat()] = x
            msg = "Prix changé" if quoi != "ouvrir" else NOMS[t] + (" : ouverte à la vente" if d.get("ouvert") else " : fermée à la vente")
        elif quoi == "numero":
            n = str(d.get("numero"))
            if n not in {str(x) for l in NUMEROS.values() for x in l}: raise Refus("Chambre inconnue")
            for j in jours(d):
                x = v["hs"].setdefault(n, {})
                if d.get("ouvert"): x.pop(j.isoformat(), None)
                else: x[j.isoformat()] = True
            msg = f"Chambre {n} " + ("ouverte" if d.get("ouvert") else "fermée")
        elif quoi == "plus":
            try: x = int(d.get("valeur"))
            except (TypeError, ValueError): raise Refus("Écrivez un nombre")
            if d.get("site") not in SITES or not 0 <= x <= 60: raise Refus("Le pourcentage doit être entre 0 et 60")
            v["plus"][d["site"]] = x; msg = f"{d['site']} : + {x} %"
        elif quoi == "essai":   # reservation d'essai du site : supprimee, la chambre redevient libre sur le site d'essai
            import direct; direct.supprimer(d.get("id")); return "Essai supprimé"
        elif quoi == "promo": nouvelle_promo(v, d); msg = "Promotion enregistrée"
        elif quoi in ("pause", "supprimer"):
            p = next((p for p in v["promos"] if p["id"] == d.get("id")), None)
            if not p: raise Refus("Cette promotion n'existe plus")
            if quoi == "pause": p["actif"] = not p["actif"]; msg = "Promotion remise en marche" if p["actif"] else "Promotion arrêtée"
            else: v["promos"].remove(p); msg = "Promotion supprimée"
        else: raise Refus("Bouton inconnu")
        hier = date.today().isoformat()  # les nuits passees sont oubliees
        for g in ("prix", "ferme", "hs"): v[g] = {k: {j: x for j, x in l.items() if j >= hier} for k, l in v[g].items()}
        ecrire(v); return msg

def controler():
    """Appele par la boucle du site : relit le fichier (repare tout seul s'il est abime) et calcule les 3 langues."""
    try:
        for l in ("fr", "es", "en"): pour_site(l)
        ETAT.update(ok=True, erreur="", controle=time.strftime("%d/%m %H:%M"))
    except Exception as x: ETAT.update(ok=False, erreur=type(x).__name__, controle=time.strftime("%d/%m %H:%M"))
def etat():
    try: v = lire(); return {**ETAT, "promos": len(v["promos"]), "en_cours": len(pour_site()["promos"]), "occupation_connue": occupees(date.today()) is not None}
    except Exception as x: return {**ETAT, "ok": False, "erreur": type(x).__name__}
