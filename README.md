# Projet 2027 — Logiciel central La Rocade & La Métairie

Logiciel central sur internet pour :
- **Hôtel La Rocade** (Pamiers) — 2 ou 3 ordinateurs
- **Hôtel La Métairie** (Cordes-sur-Ciel) — au moins 2 ordinateurs
- **Le téléphone d'Ivo**

Toutes les informations s'affichent en même temps sur tous les appareils.
Les ordres donnés depuis le téléphone ou un ordinateur (ex. « prix La Métairie aujourd'hui : 85 € ») sont exécutés automatiquement.

## Serveur
- Hébergeur principal : **Infomaniak** (VPS Lite, Suisse)
- Copie de secours : chaque nuit, chez un autre hébergeur
- Le logiciel tourne seul, sans consommer de crédits Claude

## Contenu prévu (dans l'ordre)
1. Socle du serveur : sécurité, mises à jour automatiques, contrôle automatique qui répare les pannes, copie de secours
2. Page à gros boutons pour le téléphone
3. Factures automatiques 115 et Conseil Départemental (VosFactures)
4. Prix des chambres (Amenitiz) pour les deux hôtels
5. Comptabilités de toutes les sociétés (PIC 09, MASEHO…)
6. Fiches de paye
7. Les autres logiciels créés ensemble (commande QR restaurant, prix de revient, SMS arrivées tardives…)

## Organisation des dossiers
- `serveur/` : installation et réglages du serveur
- `docs/` : explications en français simple

## Important
Ce dépôt est public : il ne contient **jamais** de données, de mots de passe ni de chiffres. Seulement les programmes.

## Démarrage du serveur (une seule fois)
```
curl -fsSL https://raw.githubusercontent.com/larocade-projet2027/projet-2027a/main/serveur/demarrage.sh | sudo bash
```
Ensuite le serveur récupère tout seul les nouveautés toutes les 5 minutes.
