---
name: frontend-angular
description: Guide for developing on the NetCM Angular 21 + VMware Clarity frontend
---

# Angular Frontend

## Structure

- `frontend/src/app/` : components, pages, services (including `websocket.service.ts`) and models (`api.models.ts`).
- `frontend/public/assets/i18n/` : translation files (`fr.json`, `en.json`) — keys must stay in sync.
- `frontend/nginx.conf` : serves the static build and proxies `/api/`, `/admin/`, `/ws/` to `backend:8000` ; `/static/` is served locally (alias).

## Commands

```bash
cd frontend
npm install
npm start          # ng serve with /api -> http://localhost:8000 proxy
npm run build      # production build
npm test           # Vitest unit tests (.spec.ts files)
npm run test:e2e   # Playwright E2E tests (frontend/e2e/, auto-starts backend + frontend)
npm run lint       # ESLint (angular-eslint)
npm run format:check # Prettier
```

## Conventions

- Framework: standalone Angular 21, VMware Clarity UI (`@clr/angular` 18.6). `@angular/build` builders (application, dev-server, unit-test).
- Templates and styles in separate `.component.html` / `.component.scss` files (templateUrl/styleUrl).
- Paginated lists: use `app-pagination` and pass `page` + filters to the server ; responses `{count, next, previous, results}`.
- Real-time: use `websocket.service.ts` for `/ws/` ; preserve the Upgrade proxy in `nginx.conf`.
- Unit specs on services (`*.spec.ts`) ; validate with `npm test` and `npm run build`.
- API TypeScript models are in `src/app/models/api.models.ts` : keep them aligned with DRF serializers.
- **i18n**: use the `translate` pipe in templates and `translate.instant()` in TypeScript. Add every new UI text to both `fr.json` and `en.json`. Enum display values (status, platform, role...) use keys like `taskStatus.<value>`, `platform.<value>`, `role.<value>`.
