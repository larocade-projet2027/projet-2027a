# Robot des codes des chambres (La Rocade, Lock Manager 6.1)

Installé sur l'ordinateur de La Rocade (`C:\CommandeQR`). Copie ici pour mémoire.

- `codes-robot.ps1` : fait les codes dans Lock Manager (fenêtre Temporary Guest Code, jamais agrandie),
  lit l'écran avant chaque clic (ne touche jamais une chambre qui a déjà un code), imprime, envoie les codes à Ivo par e-mail.
  Jamais les bungalows 161-167 (sauf essais « ESSAI 161 »).
- `accueil-gardien.ps1` : lance le robot le lundi et le vendredi à partir de 13 h 17 (3 essais), ou sur ordre.
- `pont-serveur.ps1` : envoie l'état du robot au Cœur et lui apporte les ordres du Cœur (`/api/pont/codes-ordre`).

Ordre depuis le dépôt : `app/ordres/codes-AAAAMMJJ.json` = `{"id": "unique", "ordre": ""}` (toutes) ou `"139 142"` ou `"ESSAI 161"`.
Arrêt d'urgence : fichier `C:\CommandeQR\data\codes-robot-stop.txt`. Pause : `codes-robot-pause.txt`.
