
## Règle d'Ivo (10/12/2026) : Claude travaille UNIQUEMENT avec le Cœur
- Le Cœur (ce serveur) décide ; les ordinateurs des hôtels (Pamiers, La Métairie bas et étage) ne sont que des « bras ».
- Claude n'a pas besoin d'être relié à un ordinateur : il change le code ou dépose un ordre dans ce dépôt GitHub, le serveur le récupère toutes les 5 minutes et le distribue aux bras.
- Ordres ponctuels : `app/ordres/*.json`, liste de `{"id": "unique", "type": "ligne", "ref": "<réf. Amenitiz>", "chambre": "140"}` ou `{"id": "unique", "type": "commentaire", "ref": "<réf.>", "texte": "..."}`. Ne jamais y mettre de nom de client ni de code secret (dépôt public).
- Résultat : `https://200-234-73-222.sslip.io/sante` → `chambres.ordres_claude` (pas de données clients).
- Les programmes des ordinateurs sont dans `app/bras/` : le Cœur les distribue tout seul (gardien, toutes les 10 min ; voir `ordinateurs/LISEZ-MOI.md`). Les ordinateurs recopient aussi leur extension Chrome tout seuls.

## Règle d'Ivo (12/12/2026) : « facture Sandra » toujours dans le commentaire
- Toute réservation 115 ou Conseil Départemental que Claude crée ou modifie doit garder « FACTURE SANDRA 115 » (ou « Facture Sandra Conseil Départemental ») dans le commentaire. Vérifier avant d'envoyer un ordre « commentaire » : le nouveau texte REMPLACE l'ancien.
- Filet de sécurité dans `app/chambres.py` (`avec_sandra`) : le Cœur le rajoute tout seul à chaque envoi de Pamiers.
