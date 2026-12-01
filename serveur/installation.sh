#!/usr/bin/env bash
# Projet 2027 — installation unique du serveur Infomaniak (Ubuntu/Debian).
# A lancer UNE seule fois. Ensuite tout se met a jour et se surveille tout seul.
set -euo pipefail

DEPOT="${DEPOT:-}"   # adresse du depot GitHub projet-2027 (renseignee automatiquement)
DOSSIER=/opt/projet-2027

echo "== 1. Mises a jour du systeme =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get upgrade -y
apt-get install -y git curl ufw fail2ban unattended-upgrades ca-certificates

echo "== 2. Mises a jour de securite automatiques =="
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "== 3. Pare-feu (seulement SSH et le site web) =="
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
systemctl enable --now fail2ban

echo "== 4. Docker (pour faire tourner les logiciels) =="
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

echo "== 5. Recuperation du Projet 2027 =="
if [ -n "$DEPOT" ]; then
  if [ -d "$DOSSIER/.git" ]; then git -C "$DOSSIER" pull --ff-only; else git clone "$DEPOT" "$DOSSIER"; fi
fi

echo "== 6. Controle automatique toutes les 5 minutes =="
install -m 755 "$DOSSIER/serveur/controle.sh" /usr/local/bin/projet2027-controle 2>/dev/null || true
cat > /etc/cron.d/projet2027 <<'EOF'
*/5 * * * * root /usr/local/bin/projet2027-controle >> /var/log/projet2027-controle.log 2>&1
EOF

echo "== Termine. Le serveur est pret. =="
