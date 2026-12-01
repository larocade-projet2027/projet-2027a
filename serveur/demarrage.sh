#!/usr/bin/env bash
# Projet 2027 — demarrage UNIQUE du serveur. Ensuite tout est automatique.
set -euo pipefail
DEPOT=https://github.com/larocade-projet2027/projet-2027a
DOSSIER=/opt/projet-2027

export DEBIAN_FRONTEND=noninteractive
apt-get update -y && apt-get install -y git
if [ -d "$DOSSIER/.git" ]; then git -C "$DOSSIER" pull --ff-only; else git clone "$DEPOT" "$DOSSIER"; fi
bash "$DOSSIER/serveur/installation.sh"
echo ""
echo "=============================================="
echo "  C'EST FINI. Le serveur Projet 2027 est pret."
echo "  Vous pouvez fermer Termius."
echo "=============================================="
