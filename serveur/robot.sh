#!/usr/bin/env bash
# Projet 2027 — branchement UNIQUE du serveur sur GitHub.
# Installe un petit "robot" (GitHub Actions) qui recoit ensuite tout seul
# les travaux de Claude. Usage : sudo bash robot.sh <CODE_UNIQUE>
set -euo pipefail
CODE="${1:?code unique manquant}"
DEPOT_URL="https://github.com/larocade-projet2027/projet-2027a"
UTIL=projet2027
DOSSIER=/home/$UTIL/robot

apt-get update -y && apt-get install -y curl tar jq sudo
id "$UTIL" >/dev/null 2>&1 || useradd -m -s /bin/bash "$UTIL"
echo "$UTIL ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/$UTIL && chmod 440 /etc/sudoers.d/$UTIL

VERSION=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | jq -r .tag_name | sed 's/^v//')
mkdir -p "$DOSSIER" && cd "$DOSSIER"
curl -fsSL -o robot.tgz "https://github.com/actions/runner/releases/download/v${VERSION}/actions-runner-linux-x64-${VERSION}.tar.gz"
tar xzf robot.tgz && rm robot.tgz
chown -R $UTIL:$UTIL "$DOSSIER"
./bin/installdependencies.sh || true

sudo -u $UTIL ./config.sh --unattended --replace --url "$DEPOT_URL" --token "$CODE" \
  --name serveur-infomaniak --labels projet2027
./svc.sh install $UTIL
./svc.sh start
echo "== Robot installe. Le serveur va maintenant s'installer tout seul. =="
