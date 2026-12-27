---
name: frontend-angular
description: Guide pour développer sur le frontend Angular 21 + VMware Clarity de NetCVP
---

# Frontend Angular

## Structure

- `frontend/src/app/` : composants, pages, services (dont `websocket.service.ts`) et modèles (`api.models.ts`).
- `frontend/nginx.conf` : sert le build statique et proxifie `/api/`, `/admin/`, `/ws/` vers `backend:8000` ; `/static/` est servi en local (alias).

## Commandes

```bash
cd frontend
npm install
npm start          # ng serve avec proxy /api -> http://localhost:8000
npm run build      # build de production
npm test           # tests unitaires Vitest (specs .spec.ts)
npm run lint       # ESLint (angular-eslint)
npm run format:check # Prettier
```

## Conventions

- Framework : Angular 21 standalone, UI VMware Clarity (`@clr/angular` 18.6). Builders `@angular/build` (application, dev-server, unit-test).
- Templates et styles dans des fichiers `.component.html` / `.component.scss` distincts (templateUrl/styleUrl).
- Listes paginées : utiliser `app-pagination` et passer `page` + filtres au serveur ; réponses `{count, next, previous, results}`.
- Temps réel : utiliser `websocket.service.ts` pour `/ws/` ; préserver le proxy Upgrade dans `nginx.conf`.
- Specs unitaires sur les services (`*.spec.ts`) ; valider avec `npm test` et `npm run build`.
- Les modèles TypeScript des API sont dans `src/app/models/api.models.ts` : les aligner avec les serializers DRF.
