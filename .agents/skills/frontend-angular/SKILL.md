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
```

## Conventions

- Framework : Angular 21 standalone, UI VMware Clarity (`@clr/angular` 18.6).
- Temps réel : utiliser `websocket.service.ts` pour `/ws/` ; préserver le proxy Upgrade dans `nginx.conf`.
- Pas de tests unitaires configurés pour l'instant : valider avec `npm run build`.
- Les modèles TypeScript des API sont dans `src/app/models/api.models.ts` : les aligner avec les serializers DRF.
