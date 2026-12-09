#!/usr/bin/env bash
# Projet 2027 — sauvegarde chiffree de toutes les donnees du serveur, chaque nuit.
# Le fichier chiffre part dans le dossier partage (Partage hotels/_sauvegarde-serveur) : il arrive tout seul sur les 3 ordinateurs.
# 7 copies tournantes (une par jour de la semaine). La cle de dechiffrement est envoyee une seule fois par e-mail a Ivo.
set -uo pipefail
DONNEES=/var/lib/projet2027
CLE=/root/.projet2027-sauvegarde.cle
DEST="$DONNEES/partage/Partage/_sauvegarde-serveur"
ETAT="$DONNEES/sauvegarde-etat.json"
if [ ! -s "$CLE" ]; then
  umask 077; openssl rand -base64 33 | tr -d '\n' > "$CLE"
  cp "$CLE" "$DONNEES/cle-sauvegarde-a-envoyer.txt"; chmod 600 "$DONNEES/cle-sauvegarde-a-envoyer.txt"
fi
mkdir -p "$DEST"
JOUR=$(LC_ALL=C date +%u-%A)
FICH="$DEST/serveur-$JOUR.tar.gz.chiffre"
if tar czf - -C "$DONNEES" --exclude=./partage --exclude=./cle-sauvegarde-a-envoyer.txt . 2>/dev/null \
   | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$CLE" -out "$FICH.tmp"; then
  mv "$FICH.tmp" "$FICH"; chown -R 1000:1000 "$DEST"
  printf '{"ok":true,"quand":"%s","fichier":"%s","taille":%s}\n' "$(date +%s)" "$(basename "$FICH")" "$(stat -c %s "$FICH")" > "$ETAT"
else
  rm -f "$FICH.tmp"
  printf '{"ok":false,"quand":"%s"}\n' "$(date +%s)" > "$ETAT"
fi
chmod 644 "$ETAT"
