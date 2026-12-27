# ADR-0003 : Drivers réseau — simulateur et Netmiko

- **Statut :** Accepté
- **Date :** 2026-12

## Contexte

Le projet doit fonctionner sans équipements physiques (développement, démo, tests) tout en permettant un usage réel en production.

## Décision

Un pattern **driver** abstrait (`drivers/base.py`) avec une factory (`drivers/factory.py`) :

- **`SimulatedDriver`** : mode hybride/simulateur qui génère des transcripts CLI EOS/IOS/IOS XE réalistes et met à jour la `running-config` simulée. Permet de tester tout le workflow sans matériel.
- **`NetmikoDriver`** : SSH via Netmiko pour EOS, IOS, IOS XE.
- **`AristaEAPIDriver`** : Arista eAPI (JSON-RPC) via Requests.

Le mode est choisi par équipement (`Device.connection_mode`, `Device.transport`).

## Conséquences

- Ajouter un driver = implémenter l'interface de base et l'enregistrer dans la factory.
- La ligne `__SIMULATE_ERROR__` dans un configlet simule une erreur d'exécution (utile pour tester la gestion d'erreur des change controls).
- Les drivers réels ne doivent jamais être invoqués en mode simulé.
