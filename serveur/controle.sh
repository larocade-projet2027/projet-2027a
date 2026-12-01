#!/usr/bin/env bash
# Projet 2027 — controle automatique (toutes les 5 minutes).
# Verifie que tout marche et repare seul. Ecrit un message seulement si la reparation echoue.
DOSSIER=/opt/projet-2027
PROBLEMES=()

# 1. Docker tourne ?
systemctl is-active --quiet docker || { systemctl restart docker; sleep 5; systemctl is-active --quiet docker || PROBLEMES+=("Docker ne redemarre pas"); }

# 2. Le robot GitHub tourne ? (c'est lui qui recoit les travaux de Claude)
for S in $(systemctl list-units --all --plain --no-legend 'actions.runner.*' | awk '{print $1}'); do
  systemctl is-active --quiet "$S" || { systemctl restart "$S"; sleep 5; systemctl is-active --quiet "$S" || PROBLEMES+=("Robot GitHub arrete"); }
done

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
