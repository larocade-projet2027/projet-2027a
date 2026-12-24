# Pages Accueil des ordinateurs reliees en direct par le Coeur (24/12/2026, demande d'Ivo : « les 3 bras se mettent a jour en 5 secondes »).
# Le programme lien-coeur.ps1 de chaque ordinateur envoie ses commentaires et reservations manuelles des qu'ils changent,
# et demande chaque seconde s'il y a du nouveau. Donnees clients : seulement dans /data/partage-pages, jamais dans le depot.
# Regles de fusion (memes que accueil.ps1) : commentaire = le plus recent gagne ; reservation manuelle = une annulation
# ou un paiement fait sur un ordinateur vaut partout, le reste ne change jamais apres la creation.
import json, os, re, threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

DOSSIER = os.path.join(os.environ.get("DATA", "/data"), "partage-pages")
HOTELS = ("rocade", "metairie")
CHAMPS = ("id", "nom", "prenom", "entreprise", "tel", "email", "personnes", "chambre", "arrivee", "depart", "note", "creeLe")
PARIS = ZoneInfo("Europe/Paris")
VERROU = threading.Lock()
_etat = None
_vus = {}


def maintenant(): return datetime.now(PARIS).replace(tzinfo=None)


def _tics(d): return ((d - datetime(1, 1, 1)) // timedelta(microseconds=1)) * 10


def quand(c):
    """Moment du commentaire, en « ticks » Windows (m = precis ; d = a la minute pour les anciens)."""
    if re.fullmatch(r"\d{18}", str(c.get("m") or "")): return int(c["m"])
    try: return _tics(datetime.strptime(str(c.get("d")), "%d/%m/%Y %H:%M"))
    except Exception: return 0


def _charger():
    global _etat
    if _etat is None:
        f = os.path.join(DOSSIER, "etat.json")
        try:
            with open(f, encoding="utf-8") as h: _etat = json.load(h)
        except FileNotFoundError:
            # version de depart unique : si le fichier est perdu, tous les ordinateurs renvoient tout
            _etat = {"v": int(datetime.now().timestamp()) * 1000, "hotels": {k: {"com": {}, "man": {}} for k in HOTELS}}
    return _etat


def _ecrire(e):
    os.makedirs(DOSSIER, exist_ok=True)
    f = os.path.join(DOSSIER, "etat.json"); t = f + ".tmp"
    with open(t, "w", encoding="utf-8") as h: json.dump(e, h, ensure_ascii=False)
    os.chmod(t, 0o600); os.replace(t, f)


def _fusion_com(dest, recus, limite):
    n = 0
    for i, c in (recus or {}).items():
        if not re.fullmatch(r"[0-9A-Za-z_-]{1,40}", str(i)) or not isinstance(c, dict): continue
        q = quand(c)
        if not q or q > limite: continue
        neuf = {"t": str(c.get("t") or "")[:2000], "d": str(c.get("d") or "")[:16]}
        if re.fullmatch(r"\d{18}", str(c.get("m") or "")): neuf["m"] = str(c["m"])
        vieux = dest.get(i)
        if vieux and (vieux["t"] == neuf["t"] or (q, neuf["t"].encode("utf-16-be")) <= (quand(vieux), vieux["t"].encode("utf-16-be"))): continue
        dest[i] = neuf; n += 1
    return n


def _nombre(v):
    try: return round(float(v or 0), 2)
    except Exception: return 0.0


def _fusion_man(dest, recus):
    n = 0
    for m in recus or []:
        if not isinstance(m, dict): continue
        i = str(m.get("id") or "")
        if not re.fullmatch(r"M\d{1,6}|C[0-9A-Fa-f]{8}", i): continue
        if not all(re.fullmatch(r"\d{4}-\d\d-\d\d", str(m.get(k) or "")) for k in ("arrivee", "depart")): continue
        if not re.match(r"\d{4}-\d\d-\d\d", str(m.get("creeLe") or "")): continue
        v = dest.get(i)
        if v is None:
            v = {k: str(m.get(k) or "")[:1000] for k in CHAMPS}
            v.update(total=_nombre(m.get("total")), regle=_nombre(m.get("regle")), annulee=m.get("annulee") is True)
            dest[i] = v; n += 1; continue
        if v["creeLe"] != str(m.get("creeLe")) or v["arrivee"] != str(m.get("arrivee")): continue   # autre reservation avec le meme numero : jamais melangee
        if m.get("annulee") is True and not v["annulee"]: v["annulee"] = True; n += 1
        if _nombre(m.get("regle")) > v["regle"]: v["regle"] = _nombre(m.get("regle")); n += 1
    return n


def echange(poste, corps):
    """corps = {v: derniere version connue, hotels: {rocade: {com: {...}, man: [...]}}} ; hotels seulement si quelque chose a change."""
    with VERROU:
        e = _charger(); n = 0
        limite = _tics(maintenant() + timedelta(minutes=10))
        for k in HOTELS:
            r = (corps.get("hotels") or {}).get(k)
            if isinstance(r, dict): n += _fusion_com(e["hotels"][k]["com"], r.get("com"), limite) + _fusion_man(e["hotels"][k]["man"], r.get("man"))
        if n:
            vieux = (maintenant() - timedelta(days=60)).strftime("%Y-%m-%d")
            for k in HOTELS: e["hotels"][k]["man"] = {i: m for i, m in e["hotels"][k]["man"].items() if m["depart"] >= vieux}
            e["v"] += 1; _ecrire(e)
        _vus[poste] = maintenant()
        if corps.get("v") == e["v"]: return {"v": e["v"]}
        return {"v": e["v"], "hotels": {k: {"com": e["hotels"][k]["com"], "man": list(e["hotels"][k]["man"].values())} for k in HOTELS}}


def resume():
    """Pour /sante : aucune donnee client."""
    with VERROU:
        n = maintenant()
        return {p: "relié" if (n - t).total_seconds() < 30 else "plus de nouvelles depuis " + t.strftime("%d/%m %H:%M") for p, t in _vus.items()}
