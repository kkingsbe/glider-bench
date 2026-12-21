# Mission Control frontend

React 19 + TypeScript (strict) + Vite, with charts in Observable Plot. Every page is React: the
shell (`src/shell/`), the runs home (`src/home/`), a run (`src/run/`), Compare (`src/compare/`) and
the dialogs (`src/dialogs/`). `src/legacy/` keeps the shared API, formatting and status helpers, the
global CSS (tokens and shell) and the three.js 3D view (`plate3d.js`), which the run page mounts through a thin wrapper until it is
rewritten in react-three-fiber.

Requires Node 22+ (`.nvmrc` pins 24).

```sh
npm ci            # install from the lockfile
npm run dev       # http://localhost:5173, proxies /api and /brochure to the Python server
npm run build     # production build
npm run typecheck && npm run lint && npm run format:check && npm test
```

## Dev server

Start the backend (`gliderbench ui`, default `http://127.0.0.1:8770`), then `npm run dev`. To use
another backend: `MC_API_URL=http://127.0.0.1:9000 npm run dev`. The proxy rewrites the `Origin`
header to the backend's, because the Python server rejects cross-origin requests.

## Build output

`npm run build` empties and writes `src/gliderbench/mission_control/static/` (`index.html` plus
hashed files in `assets/`, all referenced under `/static/`). That directory is git-ignored; the
Python server serves it, so build before running `gliderbench ui` from a checkout.
