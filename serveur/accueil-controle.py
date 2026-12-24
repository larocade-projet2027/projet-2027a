#!/usr/bin/env python3
"""Projet 2027 - compare les pages Accueil des ordinateurs des hotels (lance par le controle toutes les 5 minutes).

Chaque ordinateur ecrit son resume dans le dossier partage (Partage hotels/_controle-accueil/<ORDINATEUR>.json) :
numeros de reservation + empreinte des commentaires, sans noms. Ici on verifie que chaque page est vivante,
a jour, et que toutes montrent la meme chose. Ecrit l'etat dans /var/lib/projet2027/accueil-etat.json et
affiche "PROBLEME: ..." seulement pour ce qui dure (pas pour un decalage de quelques secondes).
"""
import glob, json, os, time
from datetime import datetime
from zoneinfo import ZoneInfo
PARIS = ZoneInfo("Europe/Paris")  # les ordinateurs ecrivent l'heure de Paris, le serveur est en heure UTC

DOSSIER = "/var/lib/projet2027/partage/Partage/_controle-accueil"
ETAT = "/var/lib/projet2027/accueil-etat.json"
NOMS = {"DESKTOP-K6P91AR": "La Rocade (Pamiers)", "DESKTOP-TKO2OLM": "La Metairie etage", "HOTELMETAIRIE": "La Metairie reception"}
HOTELS = {"rocade": "La Rocade", "metairie": "La Metairie"}

def lire(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8-sig") as f: return json.load(f)
    except Exception: return defaut

ancien = lire(ETAT, {})
maintenant = time.time(); h = datetime.now(PARIS).hour; journee = 6 <= h < 23  # le personnel regarde la page des 6 h du matin
DIRECT = "/var/lib/projet2027/bras-rapports"  # 13/12/2026 : rapports envoyes directement au Coeur (sans dossier partage)
rapports = {}
for f in glob.glob(os.path.join(DOSSIER, "*.json")) + glob.glob(os.path.join(DIRECT, "*.json")):
    if os.path.basename(f) == "LMEXPLORE.json" or f.endswith("-FOND.json"): continue  # resultat d'une exploration, pas un ordinateur (24/12/2026)
    r = lire(f, None)
    if not isinstance(r, dict): continue
    pc = str(r.get("ordinateur") or os.path.basename(f)[:-5]).upper()
    try: age = maintenant - datetime.fromisoformat(r.get("quand", "")[:19]).replace(tzinfo=PARIS).timestamp()
    except Exception: age = 10 ** 9
    if pc not in rapports or age < rapports[pc][1]: rapports[pc] = (r, age)  # garde le plus recent (partage ou direct)

etat = {"quand": datetime.now(PARIS).strftime("%d/%m/%Y %H:%M"), "ordinateurs": [], "differences": {}}
problemes = []
for pc in sorted(set(NOMS) | set(rapports)):
    nom = NOMS.get(pc, pc)
    if pc not in rapports:
        etat["ordinateurs"].append({"nom": nom, "installe": False}); continue
    r, age = rapports[pc]
    o = {"nom": nom, "installe": True, "minutes": int(age // 60), "page": r.get("page"), "version": r.get("version"),
         "reparations": r.get("reparations") or [], "hotels": {},
         "diagnostic": {k: v for k, v in (r.get("diagnostic") or {}).items() if k not in ("journal",)}}
    for k, v in (r.get("hotels") or {}).items():
        o["hotels"][k] = {"secondes": v.get("secondes"), "miseAJour": v.get("miseAJour"), "reservations": len(v.get("lignes") or [])}
    etat["ordinateurs"].append(o)
    limite = 30 * 60 if pc == "DESKTOP-K6P91AR" else 2 * 3600  # Pamiers doit marcher 24/24 : alerte au bout de 30 min
    dg = r.get("diagnostic") or {}
    if age < 20 * 60 and (dg.get("factures_bloquees") or 0) > 0:
        problemes.append(f"Factures automatiques {nom} : {dg['factures_bloquees']} facture(s) VosFactures bloquee(s) (3 essais ou plus)")
    if age < 20 * 60 and (dg.get("attribution_aucune") or 0) > 0:
        problemes.append(f"Attribution des chambres {nom} : aucune chambre libre trouvee pour {dg['attribution_aucune']} reservation(s) aujourd'hui")
    for x in list(dict.fromkeys(dg.get("factures_retirees_24h") or []))[:3]:  # 16/12/2026 : la meme facture n'est signalee qu'une fois
        problemes.append(f"Factures automatiques {nom} : facture retiree de la file ({x}) - a verifier dans VosFactures")
    if journee and age > limite:
        problemes.append(f"Page Accueil {nom} : aucune nouvelle depuis {int(age // 60)} min (ordinateur eteint, endormi ou bloque au redemarrage ?)")
    elif age < 20 * 60:
        if not r.get("page"):
            problemes.append(f"Page Accueil {nom} : ne repond plus, meme apres relance automatique")
        elif journee:
            for k, v in (r.get("hotels") or {}).items():
                s = v.get("secondes")
                if isinstance(s, int) and s > 30 * 60:
                    problemes.append(f"Page Accueil {nom} : reservations {HOTELS.get(k, k)} pas a jour depuis {s // 60} min (Chrome deconnecte d'Amenitiz ?)")

# Comparaison : seulement entre pages vivantes et a jour (moins de 15 min), et seulement si la difference dure 2 controles
frais = {pc: r for pc, (r, age) in rapports.items() if age < 15 * 60 and r.get("page")}
for k, hn in HOTELS.items():
    ens = {pc: set((r.get("hotels") or {}).get(k, {}).get("lignes") or []) for pc, r in frais.items()
           if isinstance((r.get("hotels") or {}).get(k, {}).get("secondes"), int) and r["hotels"][k]["secondes"] < 600}
    if len(ens) < 2: continue
    tous = set().union(*ens.values())
    ecarts = {}
    for pc, s in ens.items():
        manque = tous - s
        # une ligne manque si la majorite des autres l'ont
        ids = sorted({l.split("|")[1] for l in manque if sum(l in s2 for s2 in ens.values()) > len(ens) / 2})
        if ids: ecarts[NOMS.get(pc, pc)] = ids
    if ecarts:
        etat["differences"][k] = ecarts
        avant = (ancien.get("differences") or {}).get(k) or {}
        for nom, ids in ecarts.items():
            if set(ids) & set(avant.get(nom) or []):
                problemes.append(f"Pages Accueil {hn} pas pareilles : l'ordinateur {nom} n'affiche pas comme les autres {len(ids)} reservation(s) "
                                 f"(ex. n° {', '.join(ids[:3])} : commentaire ou dates differents)")

# Coeur en fond (24/12/2026) : tourne meme sans session Windows ; previent s'il ne donne plus de nouvelles
etat["fond"] = {}
for f in sorted(glob.glob(os.path.join(DIRECT, "*-FOND.json"))):
    fond = lire(f, None)
    if not isinstance(fond, dict): continue
    nom_f = NOMS.get(os.path.basename(f)[:-10], os.path.basename(f)[:-10])
    try: age_f = maintenant - datetime.fromisoformat(str(fond.get("quand"))[:19]).replace(tzinfo=PARIS).timestamp()
    except Exception: age_f = 10 ** 9
    etat["fond"][nom_f] = {k: fond.get(k) for k in ("quand", "mode", "pont", "page", "version")}
    if age_f > 45 * 60: problemes.append(f"Coeur en fond, {nom_f} : plus de nouvelles (ordinateur eteint, internet coupe ou mot de passe Windows change)")
etat["problemes"] = problemes
os.makedirs(os.path.dirname(ETAT), exist_ok=True)
tmp = ETAT + ".tmp"
with open(tmp, "w", encoding="utf-8") as f: json.dump(etat, f, ensure_ascii=False)
os.replace(tmp, ETAT); os.chmod(ETAT, 0o644)
for p in problemes: print("PROBLEME: " + p)
