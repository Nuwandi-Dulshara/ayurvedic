# AyurGenix AI frontend

Stage B is a React and Vite application. It has a public website, account screens, and separate patient, doctor and administration portals.

## Run locally

Use Node.js 22.12 or newer. From this directory, run:

```sh
npm ci
npm run dev
npm test
npm run build
```

Vite writes the production build to `dist/`. Configure the host to serve `index.html` for application routes. The app runs without an API URL and shows unavailable states for service-backed features.

## API integration

Copy `.env.example` to `.env.local` to configure `VITE_API_BASE_URL` and optional public contact details. The routes and response fields used in `src/services/` are a proposed contract for the backend team. Authentication uses credentialed requests and the `XSRF-TOKEN` cookie with the `X-XSRF-TOKEN` header. The future backend must enforce role, consent and resource authorization, issue and expire sessions, validate uploads, and configure credentialed CORS when required. EventSource is prepared for authenticated conversation updates.

Backend integration is required for sign-in, registration, password recovery, contact submissions, directory data, assessments and results, recommendations, consultations, appointments, messages, records, notifications, profile changes, verification and administration. Model metrics and dataset reports require published evaluation artifacts. The assessment sends only normalized symptom-list input to the proposed model interface. Pregnancy and other context travel separately. The existing Stage A dataset does not support a reliable trained disease classifier.

## Photographs

See [image-manifest.json](image-manifest.json) for exact asset paths, dimensions, aspect ratios and availability. Static assets use owner-provided photographs. Doctor profile photos and patient or verification documents require approved backend endpoints.
