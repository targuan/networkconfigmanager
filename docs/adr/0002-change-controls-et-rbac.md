# ADR-0002 : Change Controls et RBAC

- **Statut :** Accepté
- **Date :** 2026-12

## Contexte

Modifier la configuration des équipements réseau a un impact direct sur la production. Il faut une chaîne d'approbation stricte et une séparation des rôles.

## Décision

- **Trois rôles** : `OPERATOR` (gestion des équipements, configlets et tâches ; soumission des change controls), `APPROVER` (revue des diffs, approbation, rejet, exécution), `ADMIN` (accès complet).
- Un **Change Control** regroupe des tâches et suit le cycle `Brouillon → En attente d'approbation → Approuvé → Exécuté`.
- **Interdiction pour un approbateur d'approuver son propre change control** (séparation des tâches).
- **Revue obligatoire des diffs** : case de validation explicite ; un rejet exige un commentaire.
- **Exécution impossible** tant que le change control n'est pas approuvé.
- **Journal d'audit** complet des événements.

## Conséquences

- Toute évolution du workflow d'approbation doit préserver ces invariants et être couverte par des tests (`configmanager/tests.py`).
- Les permissions sont implémentées dans `configmanager/permissions.py` et les services.
