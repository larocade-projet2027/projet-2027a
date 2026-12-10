
## Règle d'Ivo (10/12/2026) : Claude travaille UNIQUEMENT avec le Cœur
- Le Cœur (ce serveur) décide ; les ordinateurs des hôtels (Pamiers, La Métairie bas et étage) ne sont que des « bras ».
- Claude n'a pas besoin d'être relié à un ordinateur : il change le code ou dépose un ordre dans ce dépôt GitHub, le serveur le récupère toutes les 5 minutes et le distribue aux bras.
- Ordres ponctuels : `app/ordres/*.json`, liste de `{"id": "unique", "type": "ligne", "ref": "<réf. Amenitiz>", "chambre": "140"}` ou `{"id": "unique", "type": "commentaire", "ref": "<réf.>", "texte": "..."}`. Ne jamais y mettre de nom de client ni de code secret (dépôt public).
- Résultat : `https://200-234-73-222.sslip.io/sante` → `chambres.ordres_claude` (pas de données clients).
- Le code installé sur les ordinateurs est aussi rangé ici (`ordinateurs/`) ; les ordinateurs recopient leur extension Chrome tout seuls.
