#!/usr/bin/env bash
# Projet 2027 — controle automatique (toutes les 5 minutes).
# Verifie que tout marche et repare seul. Ecrit un message seulement si la reparation echoue.
DOSSIER=/opt/projet-2027
PROBLEMES=()

# 1. Docker tourne ?
systemctl is-active --quiet docker || { systemctl restart docker; sleep 5; systemctl is-active --quiet docker || PROBLEMES+=("Docker ne redemarre pas"); }

# 2. Recupere les nouveaux travaux de Claude sur GitHub et les installe
if [ -d "$DOSSIER/.git" ]; then
  AVANT=$(git -C "$DOSSIER" rev-parse HEAD)
  if git -C "$DOSSIER" fetch -q origin main && git -C "$DOSSIER" reset -q --hard origin/main; then
    if [ "$AVANT" != "$(git -C "$DOSSIER" rev-parse HEAD)" ]; then
      bash "$DOSSIER/serveur/installation.sh" >> /var/log/projet2027-installation.log 2>&1 || PROBLEMES+=("Installation des nouveautes echouee")
    fi
  else
    PROBLEMES+=("GitHub injoignable")
  fi
fi

# 3. Logiciels du projet allumes ?
if [ -f "$DOSSIER/docker-compose.yml" ]; then
  docker compose -f "$DOSSIER/docker-compose.yml" up -d --remove-orphans >/dev/null 2>&1 || PROBLEMES+=("Logiciels non relances")
fi

# 4. Disque presque plein ?
UTILISE=$(df / --output=pcent | tail -1 | tr -dc '0-9')
if [ "${UTILISE:-0}" -gt 85 ]; then
  docker system prune -af >/dev/null 2>&1
  journalctl --vacuum-size=200M >/dev/null 2>&1
  UTILISE=$(df / --output=pcent | tail -1 | tr -dc '0-9')
  [ "$UTILISE" -gt 90 ] && PROBLEMES+=("Disque plein a ${UTILISE}%")
fi

# 5. La page telephone repond ?
if [ -f "$DOSSIER/docker-compose.yml" ] && ! curl -fsS -m 10 -o /dev/null http://127.0.0.1/sante; then
  docker compose -f "$DOSSIER/docker-compose.yml" up -d --force-recreate >/dev/null 2>&1
  sleep 10
  curl -fsS -m 10 -o /dev/null http://127.0.0.1/sante || PROBLEMES+=("Page telephone en panne")
fi

# 5b. Restaurant : la carte est la et se recopie bien depuis Pamiers ?
if [ -f "$DOSSIER/app/restaurant.py" ]; then
  [ -s /var/lib/projet2027/restaurant/menu.json ] || PROBLEMES+=("Carte du restaurant absente")
  if grep -q '"erreur": "' /var/lib/projet2027/restaurant/etat.json 2>/dev/null; then
    PROBLEMES+=("Carte restaurant : Pamiers injoignable (ordinateur eteint ?)")
  fi
fi

# 5c. Copies passerelle des programmes des ordinateurs identiques a app/bras (12/12/2026)
for F in attribution.ps1 attribution-locale.ps1 accueil-rapport.ps1; do
  if [ -f "$DOSSIER/ordinateurs/$F" ] && ! cmp -s "$DOSSIER/ordinateurs/$F" "$DOSSIER/app/bras/$F"; then PROBLEMES+=("Programme $F : copie passerelle differente de app/bras"); fi
done
# 5b2. Commandes du menu pas imprimees a Pamiers depuis plus de 5 minutes ?
if [ -s /var/lib/projet2027/restaurant/alerte.txt ]; then
  PROBLEMES+=("Commandes du menu pas encore imprimees a Pamiers (ordinateur de Pamiers eteint ?)")
fi

# 5c. Taches automatiques en echec ?
if grep -q '"ok": false' /var/lib/projet2027/taches.json 2>/dev/null; then
  PROBLEMES+=("Une tache automatique a echoue (voir Taches)")
fi

# 5d. Dossier partage entre les ordinateurs (Syncthing) : reglage + ordinateurs absents trop longtemps
if [ -x /usr/local/bin/projet2027-partage ]; then
  SORTIE=$(/usr/local/bin/projet2027-partage 2>&1) || true
  while IFS= read -r L; do
    case "$L" in PROBLEME:*) PROBLEMES+=("${L#PROBLEME: }");; esac
  done <<< "$SORTIE"
fi

# 5e. Pages Accueil des ordinateurs (Pamiers, Metairie bas et etage) : vivantes, a jour et identiques ?
#     + distribution des fichiers d'installation dans le dossier partage (Partage hotels/Installations)
PART=/var/lib/projet2027/partage/Partage
if [ -d "$PART" ] && [ -d "$DOSSIER/ordinateurs" ]; then
  mkdir -p "$PART/Installations"
  for F in "$DOSSIER"/ordinateurs/*.bat; do
    [ -f "$F" ] && ! cmp -s "$F" "$PART/Installations/$(basename "$F")" && cp "$F" "$PART/Installations/"
  done
  chown -R 1000:1000 "$PART/Installations" 2>/dev/null
fi
if [ -f "$DOSSIER/serveur/accueil-controle.py" ]; then
  SORTIE=$(python3 "$DOSSIER/serveur/accueil-controle.py" 2>&1) || true
  while IFS= read -r L; do
    case "$L" in PROBLEME:*) PROBLEMES+=("${L#PROBLEME: }");; esac
  done <<< "$SORTIE"
fi

# 5f. Sauvegarde de la nuit faite ? (sinon on la relance une fois)
if [ -x /usr/local/bin/projet2027-sauvegarde ]; then
  Q=$(sed -n 's/.*"quand":"\([0-9]*\)".*/\1/p' /var/lib/projet2027/sauvegarde-etat.json 2>/dev/null)
  if [ -z "$Q" ] || [ $(( $(date +%s) - Q )) -gt 108000 ] || grep -q '"ok":false' /var/lib/projet2027/sauvegarde-etat.json 2>/dev/null; then
    /usr/local/bin/projet2027-sauvegarde
    grep -q '"ok":true' /var/lib/projet2027/sauvegarde-etat.json 2>/dev/null || PROBLEMES+=("Sauvegarde de la nuit pas faite")
  fi
fi

# 6. Etat affiche sur la page telephone
mkdir -p /var/lib/projet2027
LISTE=""
# 15/12/2026 : guillemets et \ proteges, sinon un message d'erreur qui en contient rend etat.json illisible (controle vide)
for P in "${PROBLEMES[@]}"; do
  P=$(printf '%s' "$P" | tr '\000-\037' ' '); P=${P//\\/\\\\}; P=${P//\"/\\\"}
  LISTE="${LISTE:+$LISTE,}\"$P\""
done
VERSION=$(git -C "$DOSSIER" log -1 --format='%cd' --date=format:'%d/%m/%Y %H:%M' 2>/dev/null || echo "?")
ALLUME=$(uptime -p 2>/dev/null | sed -e 's/up //' -e 's/weeks\?/sem./' -e 's/days\?/j/' -e 's/hours\?/h/' -e 's/minutes\?/min/')
printf '{"date":"%s","problemes":[%s],"disque":%s,"allume":"%s","version":"%s"}\n' \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$LISTE" "${UTILISE:-0}" "$ALLUME" "$VERSION" > /var/lib/projet2027/etat.json.tmp
mv /var/lib/projet2027/etat.json.tmp /var/lib/projet2027/etat.json
chmod 644 /var/lib/projet2027/etat.json

if [ ${#PROBLEMES[@]} -gt 0 ]; then
  echo "$(date '+%F %T') A REGARDER : ${PROBLEMES[*]}"
  exit 1
fi
