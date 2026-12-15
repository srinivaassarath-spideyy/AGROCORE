# AGROCORE Command Center V2

Separate read-only React dashboard; the original application is unchanged.
Start the unified backend on 127.0.0.1:8000 with locally generated models and simulation traces. From the project root run:

```sh
npm run dev -- --config vite.v2.config.js
```

Open http://127.0.0.1:5174. Production build: `npm run build -- --config vite.v2.config.js`. Preview: `npm run preview -- --config vite.v2.config.js` (port 4174). Both proxy `/api` to the loopback backend. Do not expose the development server to the network. No new package dependencies.

Digital twin replays paired recorded traces, not live control. The Intelligence Lab distinguishes illustrative synthetic input from received telemetry. Benchmarks disclose model limitations and conservative controller trade-offs. The live monitor displays receipt freshness, not verified physical pump or sensor health. No actuation endpoints are called. Missing results should be regenerated using the existing project commands and the API restarted.

JSX was syntax-checked against TypeScript and response fields were checked using the actual unified API. The production React/Vite build and browser acceptance tests must be performed locally.
