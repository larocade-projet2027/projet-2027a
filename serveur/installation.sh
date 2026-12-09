#!/usr/bin/env bash
# Projet 2027 — installation du serveur Infomaniak (Ubuntu/Debian).
# Lancee automatiquement par le robot a chaque mise a jour. Peut tourner plusieurs fois sans risque.
set -euo pipefail
DOSSIER=/opt/projet-2027

echo "== 1. Mises a jour du systeme =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get upgrade -y
apt-get install -y git curl rsync ufw fail2ban unattended-upgrades ca-certificates

echo "== 2. Mises a jour de securite automatiques =="
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "== 3. Pare-feu (seulement SSH et le site web) =="
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 22000/tcp
ufw allow 22000/udp
ufw --force enable
systemctl enable --now fail2ban

echo "== 4. Controle automatique toutes les 5 minutes (installe en premier) =="
install -m 755 "$DOSSIER/serveur/controle.sh" /usr/local/bin/projet2027-controle
cat > /etc/cron.d/projet2027 <<'EOF2'
*/5 * * * * root /usr/local/bin/projet2027-controle >> /var/log/projet2027-controle.log 2>&1
17 3 * * * root /usr/local/bin/projet2027-sauvegarde >> /var/log/projet2027-sauvegarde.log 2>&1
EOF2
install -m 755 "$DOSSIER/serveur/sauvegarde.sh" /usr/local/bin/projet2027-sauvegarde

echo "== 5. Docker (pour faire tourner les logiciels) =="
if ! docker compose version >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh || true
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Docker officiel indisponible pour cette version d'Ubuntu : paquets Ubuntu a la place"
  apt-get install -y docker.io docker-compose-v2 || apt-get install -y docker.io docker-compose-plugin
fi
systemctl enable --now docker

echo "== 6. Logiciels du projet =="
mkdir -p /var/lib/projet2027 /var/lib/projet2027/partage
chown 1000:1000 /var/lib/projet2027/partage
install -m 755 "$DOSSIER/serveur/partage.sh" /usr/local/bin/projet2027-partage
if [ -f "$DOSSIER/docker-compose.yml" ]; then
  docker compose -f "$DOSSIER/docker-compose.yml" up -d --remove-orphans
  # Relance pour prendre la nouvelle version des programmes et de la porte d'entree
  docker compose -f "$DOSSIER/docker-compose.yml" restart
fi

/usr/local/bin/projet2027-controle || true
[ -s /var/lib/projet2027/sauvegarde-etat.json ] || /usr/local/bin/projet2027-sauvegarde || true
echo "== Termine. Le serveur est pret. =="
