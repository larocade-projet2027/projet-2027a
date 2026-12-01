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

if [ ${#PROBLEMES[@]} -gt 0 ]; then
  echo "$(date '+%F %T') A REGARDER : ${PROBLEMES[*]}"
  exit 1
fi
