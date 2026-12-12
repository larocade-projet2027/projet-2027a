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
