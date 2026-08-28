# HedgeDesk

A single-name equity **hedging dashboard**. Set a concentrated position, pick a
protection structure, and the solver returns the contract count that offsets a
chosen share of your loss at a stress price. Every payoff is shown **net of
premium**, with a burdened payoff chart and a scenario table.

![HedgeDesk dashboard](screenshots/dashboard.webp)

![Payoff chart and scenarios](screenshots/chart-and-scenarios.webp)

---

## Features

- **KPI strip** — position value, spot vs. basis, unhedged vs. hedged loss at the
  stress price, coverage, and net premium at a glance.
- **Six structures** — protective put, collar, put spread, covered call, index
  put (QQQ, beta-sized with an idiosyncratic slider), and stock replacement.
- **Coverage solver** — drag a target coverage % and it sizes the contracts to
  offset that share of the loss at your stress move (or override with a manual
  contract count).
- **Burdened payoff chart** — hedged vs. unhedged P&L across the price range,
  with spot and stress reference lines (Recharts).
- **Scenario table** — P&L by move, net of premium, including coverage and P&L
  vs. cost basis.
- **Optional live quote** — a "Pull last price" button that can call your own
  backend (see [Live quotes](#live-quotes)).

All option values use a **Black-Scholes** model at a single implied vol
(European exercise, no dividend). See [Modeling notes](#modeling-notes).

---

## Tech stack

- [React 18](https://react.dev/)
- [Vite 5](https://vite.dev/) (dev server + build)
- [Recharts 2](https://recharts.org/) (the payoff chart)

No CSS framework — the UI is a small self-contained design system built with
inline styles, so the whole app is just three runtime files plus config.

---

## Prerequisites

- **Node.js 18+** (20 LTS recommended — see `.nvmrc`)
- npm (bundled with Node). pnpm or yarn work too.

---

## Quickstart

```bash
# 1. install
npm install

# 2. run the dev server (hot reload) at http://127.0.0.1:5178
npm run dev

# 3. production build -> ./dist
npm run build

# 4. preview the production build locally
npm run preview
```

That's it — the app runs fully client-side with no backend required. All inputs
(spot, basis, IV, days, strikes, stress) can be typed in by hand.

---

## Project structure

```
hedgedesk/
├── index.html            # Vite entry HTML
├── package.json          # scripts + dependencies
├── vite.config.js        # Vite + React plugin config
├── .env.example          # optional live-quote backend config
├── .nvmrc                # Node version pin
├── screenshots/          # README images
└── src/
    ├── main.jsx          # React entry / root render
    ├── index.css         # minimal reset + body background
    └── HedgeDesk.jsx      # the entire dashboard (UI + pricing + solver)
```

`src/HedgeDesk.jsx` is fully self-contained: the Black-Scholes pricer, the
strategy definitions, the solver, the UI atoms, and the layout all live in that
one file, exporting a default `<HedgeDesk />` component. To drop it into an
existing React app, copy that file and `import HedgeDesk from "./HedgeDesk.jsx"`
(only dependency is `recharts`).

---

## Live quotes

The "Pull last price" button is **optional** and off by default in a meaningful
sense — if it can't reach a quote source, it just tells you to enter the price
manually, and everything else works.

**Recommended:** point it at your own backend by setting `VITE_QUOTE_ENDPOINT`
(copy `.env.example` to `.env`):

```bash
cp .env.example .env
# .env
VITE_QUOTE_ENDPOINT=https://your-api.example.com/quote
```

Your endpoint receives a POST with `{ "ticker": "PL" }` and must return:

```json
{ "underlying": 21.55, "qqq": 718.5, "asof": "2026-08-28, 15-min delayed" }
```

Keep any market-data or LLM API keys **on that server** — never ship them to the
browser.

**Fallback (dev/demo only):** if `VITE_QUOTE_ENDPOINT` is unset, the button
makes a direct call to the Anthropic Messages API with web search. This is not
production-ready: browsers block `api.anthropic.com` via CORS, and you must
never expose an API key in client code. Use the backend option above for a real
deployment.

---

## Deployment

`npm run build` emits a static bundle to `dist/`, which you can host on any
static host (S3 + CloudFront, Netlify, Vercel, nginx, an internal bucket, etc.).
If you wire up `VITE_QUOTE_ENDPOINT`, set it in your build environment so it is
baked into the bundle at build time.

---

## Modeling notes

- Option values are **Black-Scholes** at a single implied vol, **European**
  exercise, **no dividend**.
- Real option chains carry **skew**, so downside puts price above what this
  shows. Treat premiums as indicative, not executable.
- Payoffs are held to **expiry**. Close early and you keep time value.
- **Coverage** is measured at the stress price only.
- The index-put leg approximates the stock move as `beta`-scaled market move
  times the non-idiosyncratic share; an after-close single-name gap is ~100%
  idiosyncratic and the index put does nothing for it.
- **Nothing here is investment advice.**

---

## License

No license file is included — add your own before distributing (this was handed
off as internal source). If you want it permissive, MIT is a common choice.
