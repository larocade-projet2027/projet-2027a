#!/usr/bin/env bash
# Projet 2027 — dossier « Partage hotels » entre les ordinateurs (Syncthing sur le serveur).
# Lance par le controle toutes les 5 minutes. Peut tourner plusieurs fois sans risque.
# - autorise les ordinateurs listes dans serveur/partage-appareils.txt et leur partage le dossier
# - ecrit l'etat dans /var/lib/projet2027/partage-etat.json (affiche sur /sante)
# - ecrit "PROBLEME: ..." si le partage est en panne ou si un ordinateur n'est pas venu depuis 2 jours
DOSSIER=/opt/projet-2027
CONF=/var/lib/projet2027/partage/config/config.xml
LISTE="$DOSSIER/serveur/partage-appareils.txt"
ETAT=/var/lib/projet2027/partage-etat.json

for i in 1 2 3 4 5 6; do [ -f "$CONF" ] && break; sleep 5; done
[ -f "$CONF" ] || { echo "PROBLEME: Partage entre ordinateurs : Syncthing ne demarre pas"; exit 0; }
CLE=$(sed -n 's:.*<apikey>\(.*\)</apikey>.*:\1:p' "$CONF" | head -1)
API="http://127.0.0.1:8384/rest"
curl -fsS -m 10 -H "X-API-Key: $CLE" "$API/system/ping" >/dev/null 2>&1 || {
  docker compose -f "$DOSSIER/docker-compose.yml" restart partage >/dev/null 2>&1; sleep 15
  curl -fsS -m 10 -H "X-API-Key: $CLE" "$API/system/ping" >/dev/null 2>&1 || { echo "PROBLEME: Partage entre ordinateurs : Syncthing ne repond pas"; exit 0; }
}

CLE="$CLE" API="$API" LISTE="$LISTE" ETAT="$ETAT" python3 - <<'PY'
import json, os, time, urllib.request, datetime
api, cle = os.environ["API"], os.environ["CLE"]
def appel(chemin, methode="GET", corps=None):
    req = urllib.request.Request(api + chemin, method=methode, headers={"X-API-Key": cle, "Content-Type": "application/json"},
                                 data=None if corps is None else json.dumps(corps).encode())
    with urllib.request.urlopen(req, timeout=15) as r:
        b = r.read(); return json.loads(b) if b.strip() else None
moi = appel("/system/status")["myID"]
appareils = []
for ligne in open(os.environ["LISTE"], encoding="utf-8"):
    ligne = ligne.strip()
    if not ligne or ligne.startswith("#"): continue
    ident, _, nom = ligne.partition(" ")
    appareils.append((ident.strip().upper(), nom.strip() or ident[:7]))
# 1. Ordinateurs autorises
for ident, nom in appareils:
    try: d = appel(f"/config/devices/{ident}")
    except Exception: d = None
    if not d or d.get("name") != nom:
        appel(f"/config/devices/{ident}", "PUT", {"deviceID": ident, "name": nom, "addresses": ["dynamic"], "autoAcceptFolders": False})
# 2. Le dossier partage, avec les 10 dernieres versions de chaque fichier gardees sur le serveur
try: f = appel("/config/folders/hotels")
except Exception: f = None
voulus = sorted({moi} | {a for a, _ in appareils})
if not f or sorted(x["deviceID"] for x in f.get("devices", [])) != voulus:
    f = f or {"id": "hotels", "label": "Partage hotels", "path": "/var/syncthing/Partage", "type": "sendreceive",
              "versioning": {"type": "simple", "params": {"keep": "10", "cleanoutDays": "60"}}}
    f["devices"] = [{"deviceID": x} for x in voulus]
    appel("/config/folders/hotels", "PUT", f)
# 3. Etat
conn = appel("/system/connections").get("connections", {}); stats = appel("/stats/device")
etat = {"quand": datetime.datetime.now().strftime("%d/%m/%Y %H:%M"), "id_serveur": moi, "appareils": []}
problemes = []
for ident, nom in appareils:
    c = conn.get(ident, {}); vu = (stats.get(ident) or {}).get("lastSeen", "")
    etat["appareils"].append({"nom": nom, "connecte": bool(c.get("connected")), "vu": vu[:16].replace("T", " ")})
    if not c.get("connected") and vu and not vu.startswith("1970"):
        try: age = time.time() - datetime.datetime.fromisoformat(vu[:19]).timestamp()
        except Exception: age = 0
        if age > 2 * 86400: problemes.append(f"Partage : l'ordinateur {nom} n'est pas venu depuis plus de 2 jours (eteint ?)")
try:
    att = appel("/cluster/pending/devices") or {}
    etat["en_attente"] = [{"id": k, "nom": v.get("name", "")} for k, v in att.items()]
except Exception: etat["en_attente"] = []
tmp = os.environ["ETAT"] + ".tmp"; json.dump(etat, open(tmp, "w"), ensure_ascii=False); os.replace(tmp, os.environ["ETAT"])
os.chmod(os.environ["ETAT"], 0o644)
for p in problemes: print("PROBLEME: " + p)
PY
