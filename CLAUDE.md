
## Règle d'Ivo (10/12/2026) : Claude travaille UNIQUEMENT avec le Cœur
- Le Cœur (ce serveur) décide ; les ordinateurs des hôtels (Pamiers, La Métairie bas et étage) ne sont que des « bras ».
- Claude n'a pas besoin d'être relié à un ordinateur : il change le code ou dépose un ordre dans ce dépôt GitHub, le serveur le récupère toutes les 5 minutes et le distribue aux bras.
- Ordres ponctuels : `app/ordres/*.json`, liste de `{"id": "unique", "type": "ligne", "ref": "<réf. Amenitiz>", "chambre": "140"}` ou `{"id": "unique", "type": "commentaire", "ref": "<réf.>", "texte": "..."}`. Ne jamais y mettre de nom de client ni de code secret (dépôt public).
- Résultat : `https://200-234-73-222.sslip.io/sante` → `chambres.ordres_claude` (pas de données clients).
- Les programmes des ordinateurs sont dans `app/bras/` : le Cœur les distribue tout seul (gardien, toutes les 10 min ; voir `ordinateurs/LISEZ-MOI.md`). Les ordinateurs recopient aussi leur extension Chrome tout seuls.

## Règle d'Ivo (12/12/2026) : « facture Sandra » toujours dans le commentaire
- Toute réservation 115 ou Conseil Départemental que Claude crée ou modifie doit garder « FACTURE SANDRA 115 » (ou « Facture Sandra Conseil Départemental ») dans le commentaire. Vérifier avant d'envoyer un ordre « commentaire » : le nouveau texte REMPLACE l'ancien.
- Filet de sécurité dans `app/chambres.py` (`avec_sandra`) : le Cœur le rajoute tout seul à chaque envoi de Pamiers.

## Règle d'Ivo (14/12/2026) : plus jamais de doublon, chambre selon le nombre de personnes (115 / Département)
- Création automatique (`app/pec.py`) : 1-2 pers. → Supérieure, 3 → Triple (101-103), 4 → Familiale (104, 153, 105, 106), 5+ → 151 ; si complet on monte, jamais plus petit ; jamais bungalow ni Premium. Occupation de TOUTES les réservations (même à venir) lue dans `/data/chambres/occupation.json` (écrit par `chambres.py`).
- `/api/amz/jobs2` : une seule création à la fois, donnée à un seul robot, pas redonnée avant 15 min (`encours.json`).
- `chambres.doublons` : même nom sur des nuits qui se chevauchent → alerte « DOUBLON » à Ivo.

## Décision d'Ivo (15/12/2026) : le Cœur fait et envoie les factures 115
- `app/facturation115.py`, tâche `envoi115` à 08 h 20 le 15 (séjour 01→16) et le dernier jour du mois (16→01) : prévision du Cœur → vraies factures VosFactures → un seul PDF → envoi GMX par le pont (`/api/pont/envois` ; destinataires recopiés à Pamiers du dernier envoi 115, jamais dans le dépôt).
- Proformas déjà préparées : transformées seulement si elles correspondent à 100 % à la prévision ; sinon rien n'est créé, Ivo est prévenu et l'ancienne tâche Claude (08 h 41) reste le secours. Vraies factures déjà faites : le Cœur ne fait rien. Jamais deux fois le même envoi.
