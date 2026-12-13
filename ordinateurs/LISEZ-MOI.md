# Programmes des ordinateurs (les « bras »)

Depuis le 12/12/2026, les programmes des ordinateurs sont dans `app/bras/` et c'est le Cœur qui les distribue :
le gardien (`accueil-gardien.ps1`) de chaque ordinateur lit `https://200-234-73-222.sslip.io/bras/liste.json` toutes les 10 minutes,
télécharge ce qui a changé, vérifie l'empreinte et la syntaxe des .ps1, garde l'ancienne version (`.avant-maj`)
et revient en arrière si la page Accueil ne repart pas (empreinte refusée notée dans `data\maj-refus.txt`).

Pour changer un programme d'un ordinateur : modifier le fichier dans `app/bras/` et pousser sur main. Rien d'autre à faire.
Qui reçoit quoi : `app/bras/liste.json` (noms Windows, ou `*`).
Restent ici : l'extension Chrome (elle se recopie déjà toute seule) et `robot-amenitiz-pec.js`.

Copies « passerelle » (à garder identiques à `app/bras/`, contrôlé par le serveur) : `attribution.ps1`, `attribution-locale.ps1`, `accueil-rapport.ps1`.
Les ordinateurs qui ont encore l'ancien système (10/12) les lisent ici, et récupèrent ainsi le nouveau gardien sans que personne ne touche l'ordinateur.

## Brancher un nouvel ordinateur au Cœur (13/12/2026)
`Installer bras Projet 2027.bat` : le Cœur le recopie tout seul dans `Partage hotels\Installations` sur chaque ordinateur
(aussi téléchargeable : https://200-234-73-222.sslip.io/bras/f/installer-bras.bat — copie identique dans `app/bras/`).
Double-clic une seule fois : il télécharge depuis le Cœur ce qui manque (gardien, page Accueil, contrôle),
met La Métairie par défaut sur les ordinateurs de Cordes, crée les tâches « Projet 2027 - Gardien » et « Projet 2027 - Controle Accueil »
(toutes les 5 min), et envoie le premier rapport. Ensuite le Cœur voit l'ordinateur sur sa page d'état et le met à jour tout seul.
Noms Windows : DESKTOP-K6P91AR = Pamiers, DESKTOP-TKO2OLM = La Métairie étage, HOTELMETAIRIE = La Métairie réception.
