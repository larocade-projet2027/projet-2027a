
## Règle d'Ivo (10/12/2026) : Claude travaille UNIQUEMENT avec le Cœur
- Le Cœur (ce serveur) décide ; les ordinateurs des hôtels (Pamiers, La Métairie bas et étage) ne sont que des « bras ».
- Claude n'a pas besoin d'être relié à un ordinateur : il change le code ou dépose un ordre dans ce dépôt GitHub, le serveur le récupère toutes les 5 minutes et le distribue aux bras.
- Ordres ponctuels : `app/ordres/*.json`, liste de `{"id": "unique", "type": "ligne", "ref": "<réf. Amenitiz>", "chambre": "140"}` ou `{"id": "unique", "type": "commentaire", "ref": "<réf.>", "texte": "..."}`. Ne jamais y mettre de nom de client ni de code secret (dépôt public).
- Résultat : `https://200-234-73-222.sslip.io/sante` → `chambres.ordres_claude` (pas de données clients).
- Départ (21/12/2026) : `{"id": "unique", "type": "depart", "chambre": "101", "date": "AAAA-MM-JJ"}` → le robot de Pamiers met le départ Amenitiz du séjour en cours dans cette chambre à cette date (jamais dans le passé) ; le Cœur ne recule plus jamais ce départ (règle 115). Résultat : `/sante` → `pec.departs_claude`. Depuis le 29/12/2026, la prévision des factures 115 s'arrête aussi à cette date (`sejours_115`) ; si une proforma 115 existe déjà, la corriger aux mêmes dates.
- Les programmes des ordinateurs sont dans `app/bras/` : le Cœur les distribue tout seul (gardien, toutes les 10 min ; voir `ordinateurs/LISEZ-MOI.md`). Les ordinateurs recopient aussi leur extension Chrome tout seuls.

## Règle d'Ivo (12/12/2026) : « facture Sandra » toujours dans le commentaire
- Toute réservation 115 ou Conseil Départemental que Claude crée ou modifie doit garder « FACTURE SANDRA 115 » (ou « Facture Sandra Conseil Départemental ») dans le commentaire. Vérifier avant d'envoyer un ordre « commentaire » : le nouveau texte REMPLACE l'ancien.
- Filet de sécurité dans `app/chambres.py` (`avec_sandra`) : le Cœur le rajoute tout seul à chaque envoi de Pamiers.

## Règle d'Ivo (14/12/2026) : plus jamais de doublon, chambre selon le nombre de personnes (115 / Département)
- Création automatique (`app/pec.py`) : 1-2 pers. → Supérieure, 3 → Triple (101-103), 4 → Familiale (104, 153, 105, 106), 5+ → bungalow 161 (Ivo, 30/12/2026 : « CHAMBRE LOW COST » dans le commentaire) ; si complet on monte, jamais plus petit ; JAMAIS la 151 (pour les clients), ni Premium, ni un autre bungalow. 161 prise → rien n'est créé, Ivo est prévenu. Occupation de TOUTES les réservations (même à venir) lue dans `/data/chambres/occupation.json` (écrit par `chambres.py`).
- `/api/amz/jobs2` : une seule création à la fois, donnée à un seul robot, pas redonnée avant 15 min (`encours.json`).
- `chambres.doublons` : même nom sur des nuits qui se chevauchent → alerte « DOUBLON » à Ivo.

## Décision d'Ivo (15/12/2026) : le Cœur fait et envoie les factures 115
- `app/facturation115.py`, tâche `envoi115` à 08 h 20 le 15 (séjour 01→16) et le dernier jour du mois (16→01) : prévision du Cœur → vraies factures VosFactures → un seul PDF → envoi GMX par le pont (`/api/pont/envois` ; destinataires recopiés à Pamiers du dernier envoi 115, jamais dans le dépôt).
- Proformas déjà préparées : transformées seulement si elles correspondent à 100 % à la prévision ; sinon rien n'est créé, Ivo est prévenu et l'ancienne tâche Claude (08 h 41) reste le secours. Vraies factures déjà faites : le Cœur ne fait rien. Jamais deux fois le même envoi.

## Demande d'Ivo (19/12/2026) : « Imprimante Rocade »
- Quand Ivo dit « imprimante Rocade, imprime ça et ça » : Claude envoie UN e-mail (connecteur Gmail, boîte cordes81170@gmail.com) à comptabilite.larocade@gmail.com, objet « IMPRIMANTE ROCADE – <ce que c'est> », avec les PDF en pièces jointes. Rien d'autre à faire.
- Le Cœur (`app/impressions.py`, tâche `impressions` toutes les 2 min) garde les PDF dans `/data/impressions` (jamais dans ce dépôt public), le pont de Pamiers (`app/bras/pont-serveur.ps1`, fonction `Impressions`) les imprime sur la Brother MFC-L2730DW, une fois chacun (« 2 exemplaires » dans l'objet = 2 fois, 5 max).
- Seules les boîtes Gmail d'Ivo sont acceptées (DMARC pass). Ivo reçoit « ✅ Imprimé à La Rocade » sur pic09100 ; s'il attend plus de 15 min ou échoue, il est prévenu. Ivo peut aussi le faire lui-même : transférer un e-mail avec PDF à comptabilite.larocade@gmail.com avec « IMPRIMANTE ROCADE » dans l'objet.
- Depuis le 19/12/2026 (soir), même chose pour La Métairie : objet « IMPRIMANTE METAIRIE RECEPTION » (ordinateur HOTELMETAIRIE) ou « IMPRIMANTE METAIRIE ETAGE » (DESKTOP-TKO2OLM). Ces ordinateurs utilisent `app/bras/imprimante.ps1` (lancé par le gardien, imprimante par défaut de l'ordinateur, ou celle écrite dans `data\imprimante-nom.txt`), inscrit une fois auprès du Cœur avec sa propre clé (`/api/imprimante/*`). État visible sur `/sante` → `imprimantes_metairie`.
- 20/12/2026 (Ivo : « on ne touche jamais le bouton ») : `imprimante.ps1` réveille l'imprimante toutes les 5 min et avant chaque document (port 80/9100 touché, case « hors connexion » enlevée, SNMP du port coupé si possible) et imprime même si Windows la croit hors ligne ; diagnostic dans `/sante` → `signe` (« reveil … »).

## SMS aux clients (19/12/2026) : téléphone de l'hôtel + httpSMS
- Le Cœur envoie les SMS par httpSMS (`envoyer_sms` dans `app/app.py`, prioritaire si la clé httpSMS est enregistrée ; SMS Gateway capcom6 abandonné : compte refusé « Unauthorized »).
- Téléphone de l'hôtel : Motorola à l'étage de La Métairie, avec sa carte SIM et l'appli httpSMS (APK officiel GitHub NdoleStudio). Clé et numéro dans Réglages, case 3 bis (jamais dans ce dépôt).
- Page `/sms` : SMS d'essai à Ivo + état des derniers SMS et du téléphone. Contrôle automatique : tâche `telsms` (4 fois par jour) → alerte à Ivo via `signaler`.
- Ivo : TOUJOURS lui écrire en français. Pour le téléphone de l'hôtel (pas de Claude dessus) : QR codes affichés, instructions très courtes.

## Programme fidélité La Rocade (décision d'Ivo, 19/12/2026)
- Toutes les nuits comptent (réservations directes Amenitiz ET Booking, Expedia, Agoda…), par client, dans la même année.
- Après 10 nuits passées et payées dans l'année, la 11e nuit est offerte.
- Annoncé dans le 2e SMS aux clients (`app/sms_clients.py`, `texte_infos`). Compteur des nuits par client : À CONSTRUIRE dans le Cœur (jamais de nom de client dans ce dépôt public).
- Textes des SMS clients validés par Ivo le 19/12/2026 : `app/sms_clients.py` (accès selon la chambre 101-106 / étage, code Wi-Fi depuis les Réglages, taxe de séjour 0,78 € par adulte et par nuit seulement pour les plateformes, 2e SMS petit-déjeuner / restaurant / fidélité / commentaire pour les plateformes). Envoi automatique du soir : À BRANCHER.
- Règle d'Ivo (20/12/2026) : les 2 SMS partent à TOUS les clients du jour à partir de 14 h (pas seulement le soir). Réservation manuelle : jamais de SMS sauf si le commentaire contient « payé » (ou « PEJE », comme Ivo l'écrit, ou « paye », ou en tchèque « zaplaceno ») — `doit_envoyer` dans `app/sms_clients.py`. Le téléphone Motorola de l'hôtel : batterie « Non restreinte », économiseur désactivé, branché en permanence (sinon les SMS restent « en attente »).

## Agoda → Amenitiz automatique (demande d'Ivo, 20/12/2026)
- Tant qu'Agoda n'est pas branché sur Amenitiz : `app/agoda.py` (tâche `agoda`, toutes les 15 min) lit les e-mails « Numéro de réservation Agoda … » de toutes les boîtes Gmail du Cœur (les confirmations arrivent sur comptabilite.larocade).
- CONFIRMATION La Rocade → création par le robot de Pamiers via `/api/amz/jobs2` (même file que le 115, clé `agoda-<n°>`), chambre choisie par le Cœur selon le nombre de personnes, prix Agoda mis dans Amenitiz (`total_price_override`, sinon prix normal), nom « NOM Agoda », commentaire « <chambre> OK // AGODA <n°> // … // payé Agoda (prépayé x €) » (le mot « payé » fait partir le SMS du code ; chambre déjà payée par Agoda).
- ANNULATION, MODIFICATION, La Métairie, plusieurs chambres ou e-mail illisible → Ivo prévenu (à faire à la main). Ivo reçoit aussi « ✅ créée » ou « ⚠️ pas réussi » après le robot. Données clients dans `/data/agoda`, jamais ici.
- Étape suivante : demander à Amenitiz de brancher Agoda (Property ID Agoda dans l'e-mail de confirmation). Une fois branché, la tâche le voit (source « Agoda » dans Amenitiz) et le robot trouve les réservations déjà là (pas de doublon).

## Recherche GMX à distance (20/12/2026)
- Claude écrit `app/recherches/gmx.json` (`{"id": "unique", "mots": ["..."], "pour": "cordes81170@gmail.com"}`, jamais de nom de client) ; le pont de Pamiers (`Gmx-Chercher`, version 2026-12-20a) cherche dans les boîtes GMX avec ses mots de passe (ils restent sur l'ordinateur) et renvoie le résultat au Cœur (`/api/pont/gmx-chercher`), qui le garde dans `/data` et l'envoie par e-mail (texte + PDF) à une boîte d'Ivo (`app/recherche_gmx.py`). Une seule fois par id.

## GMX lu directement par le Cœur, sans ordinateur (accord d'Ivo, 26/12/2026)
- `app/gmx.py`, tâche `gmx` (toutes les 5 min) : lecture de tous les dossiers (boîtes ramassées comprises) toutes les 15 min, recherches `gmx.json`, et secours d'envoi des factures 115 si le pont de Pamiers est absent depuis plus de 10 min (`facturation115.secours`, jamais deux fois).
- Le mot de passe GMX est transmis UNE fois par le pont (`Gmx-Compte` → `/api/pont/gmx-compte`), essayé, puis gardé dans les réglages du serveur (`gmx_comptes`). Jamais affiché, ni dans ce dépôt, ni dans un journal. S'il change : prévenir Ivo, ne pas le reprendre sans son accord.
- Le pont de Pamiers reste le secours pour la lecture. État sans données privées : `/sante` → `gmx`.

## Fichier de Pamiers à distance (21/12/2026)
- Claude écrit `app/recherches/fichier.json` (`{"id": "unique", "chemin": "Documents\\...\\x.xlsx", "pour": "cordes81170@gmail.com"}`, chemin relatif au dossier utilisateur, .xlsx/.xls/.csv/.pdf/.docx/.txt seulement) ; le pont de Pamiers (`Fichier-Envoyer`, version 2026-12-21a) l'envoie au Cœur (`/api/pont/fichier`), qui le garde dans `/data/fichiers` et l'envoie par e-mail (`app/recherche_fichier.py`). Une fois par id ; état sur `/sante` → `fichier_pamiers`. Jamais de données clients dans le dépôt.

## Robot Amenitiz et chambres (21/12/2026, Ivo : « répare tout seul chaque panne »)
- L'extension Chrome (`ordinateurs/extension-amenitiz/`) est maintenant distribuée par le gardien comme les autres programmes : copies `app/bras/ext-bg.js` et `app/bras/ext-manifest.json` (toujours garder les deux copies identiques ; changer la version du manifest pour que Chrome recharge).
- Robot des dates (`amzChangerDepart`, v3.13) : attend la carte de la chambre jusqu'à 20 s ; si Amenitiz a enlevé la chambre (surbooking), il la remet sur la chambre du Cœur.
- Attribution (`app/chambres.py`) : le Cœur choisit TOUJOURS la chambre d'après notre page, jamais d'après la chambre proposée par le planning Amenitiz. Ordre `{"type": "occupee", "chambre": "156", "du": "AAAA-MM-JJ", "au": "AAAA-MM-JJ"}` = chambre qu'Ivo dit occupée.
- `pec.py` : un client qu'Ivo a dit parti (ordre « depart ») n'est jamais recréé à partir d'un e-mail 115 plus ancien.

## Un ordinateur déconnecté ne prend plus de travail (23/12/2026, demande d'Ivo : « que le Cœur travaille sans l'ordinateur de Pamiers »)
- Extension 3.14 : si le Chrome d'un ordinateur n'est pas connecté à Amenitiz, il ne demande aucun ordre (`/api/amz/jobs*`) ; l'ordre reste au Cœur pour l'autre ordinateur connecté (étage de La Métairie). Avant : 3 essais ratés (« Cannot access contents of the page ») et ordre perdu.
- VosFactures déconnecté : les factures restent dans la file de l'ordinateur au lieu d'être retirées après 3 essais.
- Dépendent encore de l'ordinateur de Pamiers : impression sur la Brother, codes Lock Manager, envois GMX, factures automatiques La Rocade. Après un redémarrage, rien ne repart tant que personne n'ouvre la session Windows (`connexion_auto` = false sur `/sante`).

## 24/12/2026 : SMS automatiques branchés, commentaires partagés, page qui ne se fige plus
- `app/sms_auto.py`, tâche `smsclients` (toutes les 10 min de 9 h à 22 h) : 2 SMS à chaque client du jour à partir de 14 h (règles d'Ivo dans `sms_clients.py`). Arrivées gardées dans `/data/sms` à chaque envoi de Pamiers (`tel` ajouté dans `attribution.ps1`). Codes des portes tapés par Ivo sur la page `/sms` (portail, chambres, date de fin) : gardés dans `/data/sms/codes.json`, jamais dans ce dépôt. Code absent, plus valable avant le départ du client, ou téléphone douteux → rien ne part et Ivo est prévenu. État sans données clients : `/sante` → `sms_clients`.
- Le robot des codes ne connaît pas les chiffres des codes « long déjà en place » : il ne peut pas remplir ces cases.
- `Sync-Commentaires` dans `accueil.ps1` : commentaires des 3 ordinateurs partagés par « Partage hotels\_commentaires » (le plus récent gagne ; avant le 24/12 09:30, l'ordinateur de l'hôtel fait foi).
- `attribution.ps1` : attentes courtes (8 à 10 s) et pause de 3 min si internet est coupé. Avant, la page Accueil se figeait et redémarrait en boucle (22 et 23/12).

## 24/12/2026 : « Cœur en fond » sur les 3 ordinateurs (Ivo : accès par derrière, même Windows fermé, une seule autorisation)
- `app/bras/coeur-fond.ps1` : tâche Windows « Projet 2027 - Coeur en fond », lancée au démarrage sans session ouverte. Session fermée → fait tourner le pont (GMX, fichiers, envois 115, menu) et la page Accueil avec `COEUR_FOND=1` ; session ouverte → s'efface, le gardien reprend.
- Installation UNE fois par Ivo : icône « 3 - Coeur toujours actif » (posée par le gardien) → Oui → mot de passe Windows (tapé par lui, gardé chiffré par Windows). Elle propose aussi l'ouverture automatique de Windows.
- Ne marche PAS sans session : Chrome (Amenitiz, VosFactures), Lock Manager, PDF sur la Brother (l'impression attend). Ordinateur éteint : rien ne marche.
- État : `/sante` → `accueil.fond`. Si le mot de passe Windows change, relancer l'icône (`C:\CommandeQR\installer-fond.bat`).
- Pages reliées en direct : `app/bras/lien-coeur.ps1` (chaque seconde) ↔ `app/partage_pages.py` (`/api/page/echange`, clé de chaque ordinateur) : commentaires et réservations manuelles des 2 hôtels, visibles partout en environ 5 s. Seul `accueil.ps1` écrit les fichiers de la page (`Lien-Reprendre`). Numéros des réservations manuelles par ordinateur : Pamiers M0001…, étage M100001…, réception M200001…, 4e ordinateur M300001…. État : `/sante` → `lien_pages`. Données dans `/data/partage-pages`. Les réservations Amenitiz arrivent toujours par Chrome (30 s).
- `accueil-rapport.ps1` répare le gardien s'il ne reçoit plus les mises à jour depuis 45 min (réception de La Métairie, 24/12).
- 4e ordinateur : ajouter son nom Windows dans `liste.json`, `POSTES` (impressions.py) et `NOMS` (accueil-controle.py).

## Règle d'Ivo (24/12/2026) : prolongation = MÊME chambre, on ne déménage jamais un client
- Nouvelle réservation qui suit directement un séjour du même client (115, Département, ou autre) → même chambre que le séjour en cours (`chambres.precedent`, `chambres.chambre_prolongation`, utilisée par `pec.creations`). Noms gardés seulement sur le serveur (`/data/chambres/sejours.json`).
- Si un client PAS ENCORE ARRIVÉ est prévu dans cette chambre, c'est lui que le Cœur met ailleurs (même type ou plus grand) ; Ivo est prévenu (`deplacements.json` → `chambres.problemes`). Jamais un client déjà là.

## 24/12/2026 : le robot lit tout seul les codes dans Lock Manager, même faits à la main (demande d'Ivo)
- Ordre `LIRE 142 147` au robot des codes (`app/bras/codes-robot.ps1`, `Lire-Codes`) : LECTURE SEULE. Date de fin lue sur le planning (« ==> »), code lu sur la fiche jaune par la forme EXACTE de chaque chiffre (empreintes `FORMES_CODE` / `FORMES_NUM`, valables pour l'écran 1920x1080 de Pamiers) ; au moindre doute → erreur, jamais de code deviné. N'agit qu'après 45 s sans souris ni clavier.
- Résultat `data\codes-lus.json` → pont (`Codes-Lus`) → `/api/pont/codes-lus` → `/data/sms/codes-robot.json` (jamais dans ce dépôt ni dans les journaux), puis effacé de l'ordinateur.
- `app/sms_auto.py` (`demander_lecture`) : dès 13 h 40, pour les clients du jour sans code ; une lecture sert 90 min ; 4 essais puis un par heure ; Ivo est prévenu après 2 essais ratés, avec la raison. État : `/sante` → `sms_clients.lecture`.
- Limite : le planning ne montre que 5 jours ; un client qui reste plus de 5 nuits → Ivo est prévenu, code à taper sur `/sms`.

## 25/12/2026 : écran « Commandes en direct » (Ivo : voir les commandes à l'étage de La Métairie, puis même logiciel pour l'hôtel de Seix)
- `/commandes` (`app/commandes.html`, code à 6 chiffres) : commandes du menu du Cœur, toutes les 4 s, sonnerie, bouton « C'est servi ». Les commandes de la démonstration (`/demo`) y apparaissent aussi (« DÉMO – TABLE 3 », n° D1…) ; elles s'impriment sur l'imprimante du 1er étage de La Métairie, jamais à Pamiers.
- Icône « Commandes restaurant » posée par le gardien sur DESKTOP-TKO2OLM (`commandes-restaurant.url`).
- Les anciens QR codes de Pamiers (adresse Tailscale) vont directement au logiciel de Pamiers : ces commandes n'apparaissent PAS sur `/commandes`.
- Étape suivante, après accord d'Ivo : le même logiciel pour Seix (carte, tables, imprimante et société à demander).
- Stock de la démonstration (Ivo, 25/12) : `app/recherches/demo-stock.json` (`id` nouveau = remise à ces nombres), décompté à chaque commande `/demo`, plat enlevé de la carte à 0, visible sur `/commandes` et `/sante` → `restaurant_demo.stock_demo`. Séparé du vrai stock de Pamiers.

## 25/12/2026 : se passer d'Amenitiz (Ivo a choisi Channex ; Beds24 reste en secours)
- `app/passerelle.py` + page `/tarifs` : prix, disponibilités, restrictions et réservations par Channex. Pour l'instant : espace d'essai (`staging.channex.io`) et hôtel d'essai (Twin / Double, USD) demandé par Channex pour la validation. Rien ne touche Amenitiz ni les vraies chambres. Clé `channex_cle` dans Réglages n° 6 (jamais ici). État : `/sante` → `channex`.
- Validation Channex (docs.channex.io, « PMS certification tests ») : faire les 14 essais DANS la page `/tarifs` (jamais par un script), noter les numéros d'envoi (journal de la page), remplir leur formulaire, puis démonstration en partage d'écran. Ensuite seulement : clé réelle, vraies chambres et abonnement (130 $ + 7 $ par hôtel et par mois).
- Règles tenues : changements regroupés en 1 appel, 10 appels par minute au plus, `Retry-After`, envoi complet 1 fois par 24 h au plus, réservation gardée AVANT l'accusé, jamais de carte bancaire gardée.
- `app/site_rocade.py` + `app/site/` : nouveau site de La Rocade (français, espagnol, anglais), adresse d'essai https://rocade.200-234-73-222.sslip.io. `ESSAI = True` : bandeau jaune et invisible pour Google. « Réserver » ouvre le moteur Amenitiz actuel aux bonnes dates. Photos de l'hôtel recopiées par le serveur dans `/data/site/photos`, contrôle toutes les heures, réparation toute seule. État : `/sante` → `site_rocade`.
- Ne jamais mettre `ESSAI = False` ni changer l'adresse hotelrocade.com sans l'accord d'Ivo.

## 25/12/2026 (nuit) : codes écrits par Ivo dans la page Accueil, SMS en espagnol
- `app/sms_auto.py` : le code écrit dans le commentaire de notre page (« 142 OK code 2275V », n'importe lequel des 3 ordinateurs) passe AVANT Lock Manager et la page `/sms` (`codes_ecrits` ; au moindre doute, aucun code). Si Ivo écrit un autre code que celui déjà envoyé, le client reçoit le nouveau.
- SMS en espagnol (`langue` dans `sms_clients.py`) si le commentaire dit espagnol / español / Espagne / ESP, ou si le numéro commence par +34.
- `DEMANDES` : date d'arrivée à envoyer tout de suite, même la nuit (jusqu'à 3 h). Résultat sans données clients : `/sante` → `sms_clients.demandes`.
- Code donné par Ivo dans la conversation : ne JAMAIS l'écrire dans ce dépôt. Envoyer un e-mail (connecteur Gmail, boîte cordes81170) à comptabilite.larocade@gmail.com, objet « CODE PORTE », texte : une ligne `jour AAAA-MM-JJ` (date d'arrivée) puis `153 1234V`. Le Cœur le prend en 2 minutes (`releve_codes`).
- Le téléphone de l'hôtel ne sait PAS écrire aux numéros étrangers (GENERIC_FAILURE, vu avec +34 et +1) : page `/sms`, en haut, boutons « WhatsApp » et « SMS de mon téléphone » avec le message déjà écrit (`cartes_etranger`).

## 26/12/2026 : nouveau site de La Rocade, version « ciel vivant » (demande d'Ivo : moderne, futuriste, unique, facile, donne envie de réserver)
- `app/site_rocade.py` + `app/site/` : la vraie façade (photo `ciel`, découpée par `toit.webp`) sous un ciel calculé en direct (WebGL, `site.js`) à l'heure et à la saison de Pamiers ; le curseur « À quelle heure arrivez-vous ? » change le ciel, allume les fenêtres et l'enseigne (dessins `FEUX` / `NUIT`, repères 1280 x 644 de la photo : si la photo change, tout refaire).
- Réservation rapide (Ce soir / Demain / Ce week-end), panneaux des chambres selon le nombre de personnes, fond qui suit le défilement. Sans JavaScript ni WebGL, tout reste lisible et réservable.
- Après un changement de `site.css` ou `site.js` : changer `VERSION` dans `site_rocade.py`.
- Toujours `ESSAI = True` : rien sur hotelrocade.com sans l'accord d'Ivo. Pas de photo de la piscine ni des plats : à demander à Ivo. Ne jamais mettre de faux avis.
- Téléphone D'ABORD (Ivo, 26/12 : plus de 70 % des clients réservent en route, au dernier moment) : titre, hôtel et réservation doivent tenir sur le premier écran d'un téléphone, avec un gros bouton « Ce soir » et l'appel en une touche. À revérifier à chaque changement du site.

## 26/12/2026 : imprimer SANS ordinateur (Ivo : gratuit, sans boîtier ni câble)
- `app/impression_directe.py` : prêt mais ENDORMI (pas de `/data/impressions/directe.json`). Envoie le PDF tel quel au port 9100 de la Brother si l'ordinateur est absent depuis 10 min. Jamais essayé sur une vraie imprimante.
- Manque la liaison Cœur ↔ hôtel. Vu à Pamiers : Livebox « configuration Pro » (version G03.R11.C01_08 = Livebox 7 Wifi 7) ; Orange documente un VPN nomade L2TP/IPsec sur les Livebox 5, 6 et 7 Pro. Mot de passe administrateur jamais trouvé : c'est Ivo qui le tape. Autre piste : Tailscale (déjà sur l'ordinateur de Pamiers) sur un appareil toujours allumé, par exemple un Synology s'il y en a un (son logiciel de caméras est installé).
- Ne jamais ouvrir le port d'une imprimante sur internet.
- 5 imprimantes prévues à La Rocade (Ivo, 26/12) : Brother du bureau (celle d'aujourd'hui), `ROCADE-FACTURES` (réception), `ROCADE-TICKETS-RECEPTION`, `ROCADE-TICKETS-BAR`, `ROCADE-5` (réserve). Tickets : `impression_directe.ajouter_ticket(poste, nom, texte)`. Reste à faire quand elles seront là : adresses dans `directe.json`, puis brancher les commandes du restaurant et les factures dessus.

## Plusieurs chambres dans une réservation (Ivo, 28/12/2026 : « le Cœur attribue une seule chambre, la première »)
- Amenitiz écrit « 1 x 1. Chambre Premium, 1 x 2. Chambres Supérieures ». `chambres.types_demandes` donne un type par chambre réservée ; chaque chambre reçoit son numéro (« 143 + 148 »). Avant, seul le premier « 1 x » était lu.
- Commentaire incomplet et client pas encore arrivé → complété tout seul, une seule fois (`/data/chambres/completes.json`). Client déjà là, ou chambre enlevée à la main ensuite → jamais changé, Ivo est prévenu (`manque-…`).
- Planning Amenitiz : ordre avec `lignes` (type + chambre), donné seulement à l'extension 3.15 ou plus (`/api/amz/jobs3?multi=1`).
- Contrôle : `/sante` → `chambres.plusieurs_chambres` (`chambres_manquantes` doit être 0).
- SMS : un code écrit juste après une chambre (« 143 code 2275V + 148 ») n'est jamais envoyé pour une chambre écrite après lui.

## Le Cœur contrôle lui-même les factures de La Rocade (Ivo, 28/12/2026 : « le Cœur se contrôle lui-même, pas toi »)
- `app/controle_factures.py`, tâche `factures` : 13 h 30 et 13 h 45 (tout est prêt ?), puis toutes les 5 min de 14 h à 23 h 57. Remplace l'ancienne tâche `soiree`.
- `attribution.ps1` envoie les montants des arrivées du jour (`fact`). Le Cœur recalcule chambre(s), petit déjeuner, taxe, Soirée étape, déjà payé, et compare avec la vraie facture lue dans VosFactures. Il voit aussi : facture absente, chambre pas écrite, facture en double.
- Absente à 14 h 10 → redemandée une fois à Pamiers (`vf_forcer.json`) ; toujours absente 25 min après, ou fausse depuis 10 min → e-mail à Ivo, une fois par problème, puis « réglé ». Le Cœur ne change JAMAIS une facture déjà faite.
- État sans donnée client : `/sante` → `factures_controle`. Si une règle de prix change : la changer dans `accueil.ps1` / `vosfactures.ps1` ET dans `attendu()`.
- Enveloppe de `Vf-Build` dans `accueil.ps1` (arrivées depuis le 28/12/2026) : tous les types de chambre écrits ; « payé Agoda » = chambre jamais redemandée au client ; Soirée étape à plusieurs chambres = un prix par chambre, + 40 € seulement pour une 2e personne dans la même chambre.
- Pas encore contrôlé : lignes « Repas » (commandes de la table), impression papier, factures de La Métairie.

## Ranger des PDF sur le Bureau d'un ordinateur de La Métairie (Ivo, 28/12/2026)
- E-mail (connecteur Gmail, cordes81170) à comptabilite.larocade@gmail.com, objet « BUREAU METAIRIE RECEPTION – Nom du dossier » (ou « BUREAU METAIRIE ETAGE – … »), PDF en pièces jointes : `imprimante.ps1` (2026-12-28a) les range dans ce dossier du Bureau, sans imprimer. Première ligne du texte `session: Nom Windows` = seulement le Bureau de cette session (obligatoire pour des documents personnels ; sessions vues : `/sante` → `imprimantes_metairie`).

## Codes des chambres de La Rocade faits le MATIN (Ivo, 28/12/2026)
- Lundi et vendredi, le robot (`codes-robot.ps1`) part à 9 h (avant : 13 h 17) : tout doit être imprimé avant 10 h, validé par l'équipe dès 14 h. Le Cœur contrôle à 9 h 50, 10 h 25, 11 h 10, 11 h 50 et 13 h 50 (tâche `codes`) et relance le robot ; robot prêt contrôlé à 8 h 07.
- Impression 2026-12-28b : liste lue au point près, remontée tout en haut à chaque paquet, une feuille manquée est refaite une fois. Ordre `IMPRIMER 149 151 x3` = 3 feuilles de chaque chambre (codes du jour).

## Diriger les 3 ordinateurs de n'importe lequel (Ivo, 28/12/2026)
- Bureau à distance Chrome (gratuit, Google), compte cordes81170 : « Metairie-etage » et « HotelMetairie reception » déjà en place, Pamiers installé par Ivo le 28/12/2026 à 15 h 31 (affiché « DESKTOP-K6P91AR »).
- Le gardien pose deux icônes : « Installer acces a distance » (Pamiers seulement, enlevée quand le service `chromoting` tourne ; `app/bras/acces-distance.ps1`) et « Diriger les ordinateurs » (les 3 ordinateurs). Le code à 6 chiffres est tapé par Ivo, jamais demandé ni noté.

## Chambre 161 = bungalow familial (Ivo, 28/12/2026)
- Un lit double + 2 lits superposés + un berceau : 4 personnes plus un bébé. Amenitiz l'affiche « Low Cost Double » (1 adulte) : c'est faux, ne jamais dire qu'elle est trop petite pour une famille.

## Réserver après minuit pour la nuit en cours (Ivo, 28/12/2026)
- Site d'essai, de 0 h à 7 h (heure de Paris) : le client choisit « Tout de suite » (jusqu'à midi le jour même) ou « Ce soir » (14 h → midi le lendemain). `NUIT_T` dans `site_rocade.py`, `#nuit` dans `site.js` ; voir la page comme la nuit : `/?nuit=1.5` (site d'essai seulement).
- Le moteur Amenitiz refuse la nuit commencée la veille (0 résultat, vérifié le 28/12). « Tout de suite » renvoie donc au téléphone. À CONSTRUIRE quand Ivo aura choisi le paiement en ligne : chambre libre choisie par le Cœur, paiement, puis code par SMS tout de suite.

## Paiement en ligne : essai avec Qonto (Ivo, 28/12/2026 : « ce n'est pas la solution finale »)
- `app/paiement_qonto.py`, page `/paiement` (code à 6 chiffres) : dit si les liens de paiement sont activés dans Qonto, crée un lien d'essai de 1 € SEULEMENT quand Ivo appuie, un seul ouvert à la fois, « payé » seulement si Qonto le confirme avec le bon montant. Clé Qonto : Réglages n° 5. État : `/sante` → `paiement_qonto`.
- Rien n'est relié au site des clients. L'activation dans Qonto (contrat avec Mollie) est faite par Ivo lui-même.
- Qonto encaisse par Mollie, qui peut garder environ 20 % des paiements par carte pendant 60 à 180 jours. Stancer refusé par Ivo (trop de plaintes). Piste pour la suite : CAWL (Crédit Agricole ou LCL).

## Réservations dictées par Ivo (28/12/2026 : « tu me fais une réservation pour la chambre 148… »)
- Claude envoie un e-mail privé au Cœur (même chemin que « CODE PORTE »), objet « RESERVATION ROCADE », une ligne par information : `nom:`, `prenom:` (ou Société), `chambre:` (celle dite par Ivo, sinon le Cœur choisit), `arrivee: AAAA-MM-JJ`, `depart: AAAA-MM-JJ`, `personnes: 1`, `soiree etape: oui` (prix calculé) ou `prix:` (total du séjour), `note:`. Jamais de nom de client dans ce dépôt.
- `app/resa_ivo.py`, tâche `resaivo` (toutes les 2 min) → robot Chrome par `/api/amz/jobs2?ivo=1` (extension 3.16 ou plus), créée une seule fois. La chambre dite par Ivo n'est jamais changée. Ivo reçoit « ✅ faite » ou « ⚠️ pas faite ». État sans donnée client : `/sante` → `resa_ivo`.
- Seulement La Rocade. Une arrivée passée est refusée : après minuit, mettre la date du jour et le dire à Ivo.

## « Mes prix » : notre petit programme à la place d'Amenitiz (Ivo, 29/12/2026)
- Demande d'Ivo : très simple, tout sur UNE page, un bouton par action, jamais 20 pages ; ajouter les fonctions (statistiques, etc.) seulement quand il les demande.
- `app/vente.py` + `app/gerer.html`, page `/gerer` (code à 6 chiffres) : prix par type de chambre et par nuit, type ou numéro ouvert / fermé, pourcentage Booking / Expedia / Agoda, promotions, « Annuler » (15 derniers changements). Données dans `/data/vente` (copie automatique, réparation toute seule). État : `/sante` → `vente`.
- N'agit QUE sur le nouveau site d'essai (`vente.pour_site`, `/offres/fr|es|en`). Rien ne part vers Amenitiz ni les plateformes, et rien n'en vient sauf les chambres occupées (`occupation.json`). Le bouton « Réserver » ouvre toujours Amenitiz, à SES prix.
- Prix de départ : tarifs 2027 d'Ivo (hiver / été). Un prix hors de 40 à 400 € est refusé.
- Promotions : heures répétées chaque jour (fin après minuit possible), prix spécial pour la nuit de ce soir ou cadeau. Le compte à rebours vient du serveur et l'offre dit toujours si elle revient les autres jours : ne JAMAIS afficher une fausse urgence (pratique commerciale trompeuse). Chambre complète ou fermée → promotion cachée. Ancien prix barré = vrai prix de ce soir.
- À CONSTRUIRE avant de quitter Amenitiz : réservation sur notre site avec paiement, facture et code, passerelle (WuBook interrogé le 29/12, ou Channex), import de toutes les réservations futures, puis période d'essai en double. Ne rien couper sans l'accord d'Ivo.

## Réservation directe sur notre site (Ivo, 29/12/2026 : « oui, faites des essais »)
- `app/direct.py`, pages `/reserver`, `/es/reserver`, `/en/reserver` du site d'essai : dates → chambres libres et prix total (chambre + taxe) → nom, portable, e-mail → numéro de chambre. ESSAI : rien ne part vers Amenitiz, aucun paiement, et le nom / téléphone / e-mail ne sont ni gardés ni écrits. L'essai bloque la chambre 24 h sur le site d'essai seulement (`/data/vente/essais.json`), visible et supprimable sur `/gerer`.
- Occupation inconnue ou vieille de plus de 6 h → rien n'est proposé (téléphone). Numéro de téléphone incomplet refusé (ex. il manque un chiffre : le SMS du code ne partirait pas). Low Cost / bungalows jamais proposés. Contrôle toutes les heures : `/sante` → `site_rocade.direct`.
- Avant la vraie vente : paiement, création dans Amenitiz, et compter aussi les réservations futures SANS numéro de chambre (absentes de `occupation.json`).
- `/sante` → `sms_clients.aujourdhui` = arrivées du jour. `demandes` = anciennes demandes : ne JAMAIS les prendre pour les arrivées du jour (erreur du 29/12).

## Panne du 30/12/2026 : réservation 115 sautée en silence
- Une fiche écrivait la date « 30-12-2026 » (tirets) : `lire_pdf_115` n'acceptait que les barres. `dates_barres` accepte maintenant `/`, `-` et `.`. Noms composés en majuscules : tout le nom de famille est gardé.
- Fiche illisible (nom, arrivée ou fin) → alerte « RÉSERVATION PAS FAITE » à Ivo, jamais plus de silence.
- « Jusqu'à nouvel ordre » = client stable : réservation longue (`fin_nouvel_ordre` : 30/12 → 01/05).

## Tous les 115 / Département présents bloqués jusqu'au 01/05/2027 (Ivo, 30/12/2026)
- Départ Amenitiz mis au 01/05/2027 pour les 15 séjours présents ce jour-là (`PROLONGES` dans `pec.py` : pas d'alerte « à vérifier »). Un vrai e-mail d'arrêt du 115 reste signalé. Les factures suivent les prises en charge, pas cette date.
- Amenitiz refuse une réservation de plus de 365 nuits : 162 et 163 ont une petite réservation de suite (24/04 et 31/03 → 01/05). L'enregistrement d'une longue prolongation prend 1 à 2 minutes et peut enlever le numéro de chambre ; le Cœur le remet.

## Expedia : chambre déjà payée et taxe de séjour (facture de la 146, 30/12/2026)
- Expedia avec carte virtuelle (« Virtual card » dans le commentaire Amenitiz) = chambre payée par le client à Expedia : jamais redemandée. Expedia n'envoie pas la taxe : l'extension 3.18 lit le nombre d'adultes dans Amenitiz (`/api/personnes-manquantes`, `/api/personnes` → `data\personnes.json`), `Get-Reservations` ajoute la taxe ; la facture attend ce nombre 15 min au plus.
- Le Cœur signale maintenant toute facture sans taxe de séjour. Le papier sorti de l'imprimante n'est toujours pas contrôlé.
- Petits déjeuners : écrire « PDJ » dans le commentaire suffit (personnes x nuits).

## Réservation sans numéro de téléphone : SMS à Ivo tout de suite (Ivo, 01/01/2027)
- Airbnb n'envoie souvent ni téléphone ni e-mail : les 2 SMS du client ne partent pas. `sms_auto.py` (`garder_sans_tel`, `alerte_sans_tel`, boucle de 45 s) envoie UN SMS à Ivo par réservation, 3 min après son arrivée, quelle que soit la date du séjour (23 h à 8 h : seulement arrivées du jour et du lendemain). Pas pour 115 / Département, bungalows, manuelles pas payées.
- `attribution.ps1` envoie `telok` (oui / non) pour toutes les réservations ; le numéro lui-même seulement à 2 jours près.
- Numéro ajouté dans Amenitiz (fiche Client ; adresse obligatoire : mettre « Non communiquée ») → le Cœur lit le code et envoie les SMS tout seul. Contrôle sans donnée client : `/sante` → `sms_clients.sans_telephone`.

## Qonto : autorisation OAuth obligatoire pour les liens de paiement (01/01/2027)
- La clé API (Réglages n° 5) ne permet PAS de créer ni de lire les liens de paiement (401) : lecture du compte seulement. Il faut OAuth, droits `offline_access payment_link.read payment_link.write` (jamais de droit de virement).
- Application déclarée sur developers.qonto.com avec « Sign in with Qonto » (usage « Automate your business operations », sans validation), adresse de retour `https://200-234-73-222.sslip.io/paiement/retour`. Codes collés par Ivo sur `/paiement`, puis bouton « Autoriser Qonto ». Renouvellement tout seul (jeton de 90 jours à usage unique). État : `/sante` → `paiement_qonto` (`cle_api`, `application`, `autorise`).
- Choix d'Ivo (01/01/2027) pour la vraie vente : l'argent va à MASEHO ; réservation jamais remboursée (à afficher avant le paiement) ; lancement voulu lundi 04/01 à l'adresse d'essai, Amenitiz gardé en parallèle.
- Essai réel réussi le 01/01/2027 : 1,00 € payé par carte à MASEHO. La carte est « paid » tout de suite, mais le lien reste « processing » : toujours lire `/payments` (statut du paiement et montant), jamais le statut du lien. Qonto refuse aussi (403) un programme sans `User-Agent` à son nom.

## Vraie vente sur notre site (Ivo, 01/01/2027) : réservation payée → Amenitiz, facture MASEHO, SMS
- `app/vente_directe.py` (boucle de 20 s), `/commande/<jeton>` sur le site, bouton « Ouvrir / Fermer la vente » sur `/gerer`. Fermée par défaut : seul Ivo l'ouvre, jamais Claude.
- « Essai privé » (lien secret de `/gerer`) : tout est vrai (Amenitiz, e-mail, SMS) mais le client paie 1 € et VosFactures reçoit une proforma. La réservation d'essai est à annuler à la main dans Amenitiz.
- Chambre tenue 30 min pendant le paiement (aussi pour le 115 et l'attribution) ; lien Qonto fermé AVANT de rendre la chambre ; payé en retard → même type si libre, sinon « à voir » et Ivo prévenu. Montant du lien contrôlé avant d'être montré. Réservations Amenitiz sans numéro comptées (`/data/chambres/sans-numero.json`).
- Commentaire « payé site … (facture MASEHO) » : Pamiers ne fait AUCUNE facture (`Vf-Create` dans `accueil.ps1`), `controle_factures.py` l'ignore, les SMS partent. Petit déjeuner ou repas pris sur place : facture à faire à la main.
- Extension 3.19 : téléphone et e-mail mis dans Amenitiz, même type de chambre obligatoire, un homonyme ne bloque plus la création.
- Essai réel complet réussi le 01/01/2027 (1 €) : Amenitiz en 2 min, e-mail, proforma, 2 SMS livrés. Facture : département VosFactures 1187292 (MASEHO sans logo ni tampon), vendeur « SASU MASEHO / Hôtel La Rocade ».
- Conditions de vente dans `cgv()` (3 langues), cachées derrière un clic, case obligatoire ; changer `VERSION_CGV` à chaque modification. Médiateur de la consommation : tapé par Ivo sur `/gerer`.
- État sans donnée client : `/sante` → `vente_directe`.

## Passerelle WuBook (Ivo, 01/01/2027 : « je préfère commencer par WuBook » ; remplace Channex comme premier choix, Beds24 en secours)
- `app/wubook.py`, page `/wubook` (code à 6 chiffres) : API Wired (XML-RPC, tdocs.wubook.net/wired.html, aucune certification). Jeton et numéro d'hôtel collés par Ivo, gardés dans `/data/wubook/reglage.json` (jamais ici). Compte demandé par e-mail le 01/01/2027 (help-wired@ et france@wubook.net) : réponse attendue.
- Étapes : relier (lecture seule) → préparer (6 types, 3 grilles de prix) → essai (envoi tant qu'AUCUN site n'est branché) → ouvert (bouton d'Ivo seulement, jamais Claude).
- GARDE-FOU : La Rocade est déjà dans WuBook par Amenitiz (Agoda). Un site branché et envoi pas ouvert → le Cœur n'écrit rien.
- Envoi : changements regroupés toutes les 5 min, prix = « Mes prix » + pourcentage du site ; contrôle sur 30 jours toutes les 6 h, renvoi complet si écart. Réservations : avis immédiat (`/api/wubook/avis`) + lecture toutes les 2 h, gardées avant d'être marquées lues, e-mail à Ivo.
- À CONSTRUIRE avant le vrai changement : mettre ces réservations sur notre page et dans Amenitiz (champ `integree`), recopier les réservations déjà prises, séjour minimum. Changer un site après l'autre, avec l'accord d'Ivo.
- État sans donnée client : `/sante` → `wubook`.

## Carte du restaurant et soirée étape sur le site (Ivo, 01/01/2027)
- `app/carte_site.py` : page `/restaurant` (`/es/…`, `/en/…`), publicité du restaurant et bloc « Soirée étape pour les sociétés » sur l'accueil du site d'essai. La carte est lue en direct dans `/data/restaurant/menu.json` (gestion de la carte) : ne jamais recopier les prix à la main. Produit désactivé = absent du site.
- Soirée étape (client principal, toujours mise en avant) : tout au choix dans la carte ; entrée + plat + dessert, boisson en plus ; OU deux plats, une boisson comprise. Boisson comprise = UNE seule : soda, quart de vin (25 cl) ou bière pression (30 cl). Aucun supplément sauf le Chateaubriand 360 g : + 7 € (`SUPPLEMENT_ETAPE` ; sur la facture, écrire « +7 » dans le commentaire). Prix dans `PRIX_ETAPE` (à changer aussi dans les factures).
- Confirmé par Ivo (02/01/2027) : prix des entrées, grandes salades, viandes, pâtes et suppléments, 18 pizzas à 13 €, assiette de kebab = gigot d'agneau, pizza kebab = volaille et veau, saucisse et gambas en plat du jour, vin « Malepère » (`restaurant.corriger_noms`).
- Carte entièrement relue avec Ivo le 02/01/2027 : desserts, 13 parfums de glace, boissons ; 50 cl de vin à 10,20 € pour les trois couleurs, jus à 3 €, gingembre citron à 4 €.
- Eaux ajoutées (Ivo, 02/01/2027) : eau plate 1,5 L à 2,50 € (sans marque), Perrier / San Pellegrino / Badoit 1 L à 4 €. Un prix se change dans la gestion (`/carte` du Cœur) : il part tout seul sur le site et à Pamiers.
- Nouveau produit : ajouter sa traduction dans `_TR` ; oublis visibles sur `/sante` → `site_rocade.carte.pas_traduits`.
- Mention « L'abus d'alcool… » obligatoire sous les boissons. Aucune photo de plat tant qu'Ivo n'en donne pas de vraies.

## Options et soirée étape réservées sur le site (Ivo, 02/01/2027)
- `app/options.py` : petits-déjeuners 10,90 € (nombre au choix), animal 10 € par animal et par nuit (chambre seulement, jamais au restaurant ni au petit-déjeuner ; chien guide ou d'assistance gratuit partout, c'est la loi), soirée étape : Supérieure 104,90, Premium + 10 €, 2 personnes à 2 lits séparés (Triple 101-103) 144,90. Le serveur recalcule toujours le total ; `app/site/reserver.js` ne fait que l'afficher.
- Soirée étape refusée en ligne : dimanche soir, soir où Ivo ferme le restaurant (date sur `/gerer`, `resto_ferme`), ce soir après 20 h 30, plus de 2 adultes ou enfants. Une réservation = une chambre.
- Facture MASEHO : une ligne par option (animal à 20 % de TVA par prudence, le reste à 10 % : à confirmer par le comptable), société possible (nom, adresse, SIRET). Commentaire Amenitiz : tout ce qui est déjà payé. Supplément Chateaubriand 360 g ou boisson en plus : à encaisser sur place, facture à la main.
- CSS : `.infos` et `.carte` servent déjà au formulaire de réservation ; les styles de la page restaurant sont sous `.resto` / `.lacarte`. Toujours regarder `/reserver` sur grand écran après un changement de `site.css`.
- 02/01/2027 (nuit) : ordre de l'accueil = réservation, soirée étape, avantages, chambres, restaurant, nuit heure par heure, questions, venir. « Réserver cette chambre » envoie `ch=` (la chambre voulue est gardée même si elle est grande : `offres(voulu=)`). Étapes 1-2-3 (`options.fil`). Aperçu des liens et fiche Google : `apercu()`, adresse dans `ADRESSE` (à changer avec `ESSAI` le jour du vrai lancement).
- Toujours tester la page dans les DEUX états (vente fermée et ouverte) : le bandeau `.essai` disparaît quand la vente est ouverte, et un bug de `site.js` affichait alors minuit toute la journée.
