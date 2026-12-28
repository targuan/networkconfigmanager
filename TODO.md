# TODO — Améliorations possibles

Idées d'amélioration pour NetCM, organisées par catégorie. Les items déjà réalisés sont listés en fin de fichier pour référence.

## Frontend / UX

- [ ] **Tests E2E** : ajouter des tests end-to-end (Playwright ou Cypress) sur les parcours critiques (login, déploiement de configlet, approbation change control)
- [ ] **Internationalisation (i18n)** : supporter le français et l'anglais
- [ ] **Accessibilité WCAG** : audit et correction des écarts restants (navigation clavier, lecteurs d'écran, contrastes)
- [ ] **Dashboard personnalisable** : widgets configurables par utilisateur
- [ ] **Thème Clarity personnalisé** : adapter les couleurs et la typographie à la charte NetCM
- [ ] **Mode sombre** : proposition de thème sombre

## Backend / API

- [ ] **Tests backend étendus** : porter la couverture de tests sur les endpoints devices, configlets et change-controls
- [ ] **Documentation API interactive** : exposer une UI OpenAPI/Swagger pour l'API REST
- [ ] **Rate limiting** : protéger les endpoints avec throttling (ex. Django Ratelimit)
- [ ] **Audit logs** : tracer les actions des utilisateurs (qui a déployé quelle config, quand)
- [ ] **Cache Redis** : mettre en cache les listings volumineux (devices, configlets)
- [ ] **Webhooks** : notifier des systèmes externes lors d'événements (drift détecté, tâche terminée)
- [ ] **Import/export en masse** : importer/exporter des configlets ou devices via CSV/JSON

## Configlets / devices

- [ ] **Versioning des configlets** : historiser les révisions d'un configlet avec rollback
- [ ] **Diff avancé** : comparateur de configurations plus riche (ignorer certains blocs, alignement)
- [ ] **Validation avant déploiement** : vérifier la syntaxe de la config avant push sur le device
- [ ] **Backup/restore device** : sauvegarder et restaurer la config d'un equipment depuis l'UI

## DevOps / Production

- [ ] **Alerting Prometheus** : définir des rules Alertmanager (drift détecté, tasks en échec, pod down)
- [ ] **Sauvegardes PostgreSQL automatiques** : job planifié avec rétention
- [ ] **HA Kubernetes** : passer les deployments en multi-replicas avec HPA
- [ ] **Tests E2E des images Docker** : scanner les images (Trivy) dans la CI
- [ ] **Preview environments** : déployer une preview éphémère par PR

## Déjà réalisé

- Templates et styles Angular externalisés dans des fichiers dédiés
- CI lint/tests, pagination DRF, tests Vitest
- Rename NetCVP → NetCM
- Observability (Prometheus/Grafana, logs JSON, métriques custom) et Job de migration K8s
- dette ESLint résolue, accessibilité de base
- Listes et détails séparés, filtres/pagination persistés en URL
- Breadcrumbs sur les pages détail
- Page détail de tâche
- Assignment en masse de configlets depuis le datagrid devices
- Recherche globale dans le header + vue cartes pour l'inventaire
- Détection proactive de drift et archive de l'historique running-config
- Migration du state management vers Angular signals
- Lazy loading des routes (bundle initial réduit de ~1 Mo à ~76 kB)
