#!/usr/bin/env bash
# Projet 2027 — reparation en un seul collage. Remet tout en place et affiche un resume court.
DOSSIER=/opt/projet-2027
export DEBIAN_FRONTEND=noninteractive
command -v git >/dev/null || apt-get install -y git >/dev/null 2>&1
if [ -d "$DOSSIER/.git" ]; then git -C "$DOSSIER" fetch -q origin main && git -C "$DOSSIER" reset -q --hard origin/main
else git clone -q https://github.com/larocade-projet2027/projet-2027a "$DOSSIER"; fi
bash "$DOSSIER/serveur/installation.sh" > /var/log/projet2027-reparation.log 2>&1
sleep 10
echo ""
echo "=============== RESUME POUR CLAUDE ==============="
echo "Controle auto installe : $( [ -f /etc/cron.d/projet2027 ] && echo OUI || echo NON )"
echo "Docker : $(systemctl is-active docker 2>/dev/null)"
docker ps -a --format '{{.Names}} {{.Status}}' 2>&1 | head -5
echo "Pare-feu : $(ufw status 2>/dev/null | head -1)"
if curl -fsS -m 10 -o /dev/null http://127.0.0.1/sante; then echo ">>> PAGE TELEPHONE : OK"; else echo ">>> PAGE TELEPHONE : EN PANNE"; docker logs --tail 8 $(docker ps -aq | head -1) 2>&1; tail -5 /var/log/projet2027-reparation.log; fi
echo "=================================================="
echo "Faites une capture d'ecran de ce resume et envoyez-la a Claude."
