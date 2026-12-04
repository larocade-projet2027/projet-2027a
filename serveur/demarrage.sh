#!/usr/bin/env bash
# Projet 2027 — demarrage UNIQUE du serveur. Ensuite tout est automatique.
set -euo pipefail
DEPOT=https://github.com/larocade-projet2027/projet-2027a
DOSSIER=/opt/projet-2027

export DEBIAN_FRONTEND=noninteractive
apt-get update -y && apt-get install -y git
if [ -d "$DOSSIER/.git" ]; then git -C "$DOSSIER" pull --ff-only; else git clone "$DEPOT" "$DOSSIER"; fi
bash "$DOSSIER/serveur/installation.sh" || echo "!! L'installation a rencontre un probleme (voir ci-dessus)"
echo ""
echo "=============================================="
if curl -fsS -m 10 -o /dev/null http://127.0.0.1/sante; then
  echo "  OK : LA PAGE TELEPHONE MARCHE."
  echo "  Ouvrez http://200.234.73.222 sur le telephone."
else
  echo "  PROBLEME : la page telephone ne repond pas."
  echo "  Faites une capture d'ecran et envoyez-la a Claude."
  docker ps -a 2>&1 | tail -5
fi
echo "=============================================="
