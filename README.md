# StormPilot: Weather-Aware Truck Routing

StormPilot helps a truck driver pick the safest route. It compares three truck routes and checks the forecast at the hour the truck reaches each point on each route. The weather is scored against the risk and load rules, and the app recommends the route with the least dangerous driving.

- **Live app:** https://stormpilot.onrender.com
- **API:** https://stormpilot-api.onrender.com (`/api/health` answers `{"status": "ok"}`)
- **Walkthrough:** _add the Loom link here_

The API runs on Render's free plan, which sleeps after 15 minutes without traffic. The first plan after a quiet period can take 30–60 seconds while it wakes, and the app says so while it waits.

Built with React + TypeScript (Vite, MapLibre, deck.gl) and Django + Django REST Framework.

## What it does

The user enters the origin, destination, departure time, load weight, and checkpoint spacing (10, 25 or 50 miles).

The app returns:

1. **Three truck routes** from the Valhalla router, using its truck profile with the load weight.
2. **Checkpoints** every 10, 25 or 50 miles along each route. Each one has an ETA based on the router's own time for each road section, so slow city streets and fast interstates both count correctly.
3. **Weather at each checkpoint's ETA**, taken from Open-Meteo hourly forecasts: sustained wind, gusts, rain, and snowfall. Forecasts are fetched on a grid along the trip, and each checkpoint's weather is interpolated from the four grid points around it at its own ETA.
4. **A risk level for each checkpoint** from the rules in the brief, including the load-weight rules.
5. **A recommendation** that follows the brief's order of preference, with a one-line reason saying which rule decided it.
6. **A map** with every route, colored checkpoints, ETAs and route summaries.
7. **A corridor heatmap** with a 0–48 hour slider.

Three additions make the results easier to act on:

- **Ghost Truck.** The slider controls the whole map, not only the heatmap. One truck per route moves to where it will be at the chosen hour, so you can watch whether it meets the weather. A strip under the map shows each route's risk by mile with the truck's position on it. Hovering the strip highlights the matching checkpoint on the map.
- **Storm Dodger.** Every route is scored for every departure hour in the next 24 hours, using the same ranking rules. Waiting counts as travel time, so a later departure only wins when it really avoids weather. Clicking a cell replays that departure on the map, with the checkpoint colors updated for it.
- **Load what-if.** The load rules only change at 30,000 lb and 40,000 lb, so three weight brackets cover every possible weight exactly. The table shows each route's worst level and the pick for each bracket, so the driver can see when the load is what makes a route unsafe.

## Risk rules and how ambiguous cases are handled

The thresholds come from the brief. The table has shared edges and a few open questions, and each one is settled the same way everywhere in the code. All of these rules live in [`backend/planner/risk.py`](backend/planner/risk.py), and the boundary cases are tested.

| Question | Decision | Why |
| --- | --- | --- |
| Shared band edges (rain 0.25, snow 1.0, …) | Every band includes its lower edge, so a value exactly on an edge goes to the higher band. | The safer reading. |
| Rain 1.00 in/hr, snow 3.0 in/hr | Severe, not No Travel. | The brief writes No Travel as `> 1.00` and `> 3.0`. |
| Wind ≥ 55 mph | No Travel for any load. | Brief. |
| Load rules | Severe-band wind (45–54 mph) with **more than** 30,000 lb becomes No Travel. High-band wind (35–44 mph) with **more than** 40,000 lb becomes Severe. | Brief. Exactly 30,000 or 40,000 lb does not trigger them. |
| Sustained wind or gusts | Sustained wind (10 m) sets the level. Gusts appear in the tooltip. | The table says "Wind". Classifying gusts would turn most breezy days Severe. |
| Rain | Open-Meteo's `rain` + `showers`. | Open-Meteo reports showers separately from rain. |
| Rate per hour | The forecast's hourly total for the hour containing the ETA. | Open-Meteo reports each hour's total at the end of that hour. Wind uses the nearest hour. |
| Checkpoint level | The worst of wind (after the load rules), rain and snow. | |
| Checkpoint location | Weather is interpolated (bilinear) from the corridor grid, 0.25° or about 17 mi, coarser on very long trips, at the checkpoint's own ETA. | Same scale as the global forecast models. It keeps one plan to a few hundred forecast locations, within Open-Meteo's free limits. |
| "Severe miles" | Each checkpoint stands for the road from halfway back to the previous checkpoint to halfway on to the next. These lengths add up to the route length exactly. | |
| "Average risk" | Low = 0, Moderate = 1, High = 2, Severe = 3, No Travel = 4, averaged and weighted by miles. | |
| No Travel in the ranking | Ranked before Severe miles: fewest No Travel miles first. | The brief's list leaves it out, but No Travel is worse than Severe. Routes with No Travel are flagged. |
| No forecast for an ETA | Counted as "unknown" miles, shown hatched, and warned about. Never treated as safe. | |

### Recommendation order

Routes are sorted by:

1. fewest No Travel miles,
2. fewest Severe miles,
3. fewest High miles,
4. lowest average risk,
5. shortest travel time.

Miles are compared to 0.1 mi and average risk to 0.01, so rounding noise never decides the result. The reason line names the first rule that separated the winner from each other route, for example: "Route A matches Route C on weather risk and is 61 min faster; has fewer Severe miles (0 vs 25) than Route B."

## How it works

```
React (Vercel)                         Django API (Render)
──────────────                         ────────────────────────────────────────────
Trip form ── POST /api/plan ─────────► routing.py   Valhalla truck routes (+ detour fallback)
                                       geo.py       timed route lines, checkpoints
                                       weather.py   Open-Meteo, batched + cached
                                       risk.py      rules, summaries, ranking (pure, tested)
                                       planner.py   recommendation, Storm Dodger,
          ◄──── one JSON response ──── load brackets, 49 heatmap frames
Map, slider, strip, grid
all run on that response; nothing else is fetched.
```

**One request, then everything runs in the browser.** `/api/plan` does all the network work once: one routing pass and one batched weather pass. It returns the routes, checkpoints, the 3 × 24 departure grid with per-checkpoint levels, the load brackets, and 49 hourly heatmap frames for the corridor grid. The slider, Storm Dodger and load table only read that data, so moving the slider never waits on the network.

**Smooth heatmap.** The corridor is a grid of cells (0.25° or larger for long trips) around every route, capped at 200 cells. The same grid feeds the checkpoints. Each frame stores a continuous risk index (0–4) for each cell. The slider blends the two nearest hourly frames, and deck.gl's GPU `HeatmapLayer` (mean aggregation) draws them. Each slider move costs about 7.5 ms of JavaScript in local testing, inside a 60 fps frame. The blur radius follows the zoom level so cells blend at every scale.

**Always three routes.** Valhalla often returns fewer than two alternatives, especially on short trips. Missing ones are built by routing through a detour point to the left and to the right of the main route's midpoint. Near-copies (90% or more of the path shared) are dropped, and so are detours more than 60% slower than the main route. If only one or two distinct routes really exist, the app says so.

**Free external APIs, kept within their limits.**
- Open-Meteo's free tier counts every location as a call (600 a minute, 10,000 a day). So weather is fetched only on the corridor grid, at most 200 points per plan, never once per checkpoint.
- Up to 100 locations go in one request, and each grid point's forecast is cached for the current hour, so repeating a nearby trip costs nothing.
- Plans are limited to 20 per minute per IP.
- Place search uses Photon (OpenStreetMap) through the backend, with results cached. If Photon fails, it falls back to Open-Meteo geocoding, which knows towns and cities but not street addresses.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness check. The frontend calls it on load to wake a sleeping free-tier server. |
| `GET` | `/api/geocode?q=denver` | Place search: `{results: [{label, lat, lon}]}` |
| `POST` | `/api/plan` | Plan a trip (below). |

```json
{
  "origin": {"lat": 32.7767, "lon": -96.797, "label": "Dallas"},
  "destination": {"lat": 39.7392, "lon": -104.9903, "label": "Denver"},
  "departure": "2026-12-16T15:00:00Z",
  "weight_lb": 38000,
  "interval_mi": 25
}
```

Validation:
- Interval must be 10, 25 or 50.
- Weight must be 1,000–150,000 lb.
- Departure must be between 1 hour ago and 7 days ahead.
- Origin and destination must be different places.

Errors return `400` with field messages. "No truck route found" returns `422`. A weather service failure returns `503`. Hitting the rate limit returns `429`.

## Project layout

```
backend/
  config/            Django settings (env-driven, no database)
  planner/
    risk.py          risk rules, summaries, ranking: pure functions
    geo.py           polyline decoding, timed lines, checkpoints
    routing.py       Valhalla client + detour fallback
    weather.py       Open-Meteo client, batching, caching
    planner.py       builds the full plan response
    geocoding.py     Photon place search
    views.py, serializers.py, urls.py
    tests/           72 tests: rules, geometry, weather lookup, planner, API
  scripts/smoke_plan.py   live end-to-end check against the real APIs
frontend/
  src/components/    MapView, TimeSlider, RiskStrip, StormDodger, LoadSensitivity, ...
  src/lib/           API client, types, formatting, timeline math (+ tests)
render.yaml          Render blueprint for the API
```

## Run locally

Requirements: Python 3.10+ and Node 20+. No API keys are needed.

```bash
# API on http://127.0.0.1:8010
cd backend
python -m venv .venv
.venv/Scripts/activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python manage.py runserver 127.0.0.1:8010

# Web app on http://localhost:5173 (proxies /api to the API)
cd frontend
npm install
npm run dev
```

Tests:

```bash
cd backend && python -m pytest          # 72 tests
cd frontend && npm test && npm run lint && npm run build
python backend/scripts/smoke_plan.py    # optional: live run against the real APIs
```

## Deploy

**Render (API and frontend).** In Render, choose New → Blueprint and select this repository. `render.yaml` creates:
- `stormpilot-api`, the Django web service. Render generates `DJANGO_SECRET_KEY`.
- `stormpilot`, the frontend as a static site built with `VITE_API_BASE` pointing at the API.

Optional: set `STADIA_API_KEY` on the API to use Stadia Maps' hosted Valhalla instead of the public server.

**Frontend on Vercel (alternative).**
1. Import the repository and set Root Directory to `frontend`. The Vite preset is detected.
2. Set `VITE_API_BASE` to the API URL. The API already accepts requests from any `*.vercel.app` origin.
3. New Vercel projects have Deployment Protection (Vercel Authentication) on, so visitors see a Vercel login page. To make the site public, turn it off under Project → Settings → Deployment Protection.

Environment variables (API):

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_DEBUG` | `true` | Set `false` in production. |
| `DJANGO_SECRET_KEY` | dev key when debug | Required when debug is off. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Render's hostname is added automatically. |
| `CORS_ALLOWED_ORIGINS` / `CORS_ALLOWED_ORIGIN_REGEXES` | localhost:5173 | Frontend origins allowed to call the API. |
| `VALHALLA_URL` | public FOSSGIS server | Routing endpoint. |
| `STADIA_API_KEY` | empty | Use Stadia Maps' hosted Valhalla instead. |
| `PLAN_RATE_LIMIT` | `20/min` | Per-IP limit on `/api/plan`. |

## Limitations

- **Driver hours of service are not modeled.** ETAs assume continuous driving, so on trips over 11 hours, real arrival times are later than shown and the weather is sampled at those earlier times. Adding the 30-minute and 10-hour breaks to the timed line would be the next improvement.
- **Public services.** The default router (FOSSGIS Valhalla) and Open-Meteo are free, shared services. A plan uses up to 200 Open-Meteo locations, so many new trips in the same minute can hit Open-Meteo's per-minute limit. The app then shows "try again in a minute". A Stadia key and a paid Open-Meteo plan remove these limits.
- **The forecast is a forecast.** Each checkpoint uses one model run, not an ensemble, so confidence is not shown. The free Render plan also sleeps when idle: the first request after a quiet period takes about 30–60 s, and the UI says so while it waits.
- **Truck restrictions.** Valhalla's truck profile uses the gross weight. Height, axle load and hazmat restrictions use its defaults.
