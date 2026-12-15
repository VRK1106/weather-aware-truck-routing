# Loom walkthrough script (target 7–8 minutes)

Before recording:

1. Open the hosted app once, a few minutes early. The free Render API sleeps when idle, and the first plan wakes it.
2. Pick a demo trip with real weather. Forecasts change daily, so test the example chips first:
   - Denver → Salt Lake City and Spokane → Seattle often have mountain snow in winter.
   - Charlotte → Wilmington had coastal rain and wind on Dec 16.
   - You can also scan for active weather on the heatmap of a long trip, such as Dallas → Denver.
3. Use a load around 38,000 lb, so the load table shows the 40,000 lb rule nearby.
4. Have the GitHub repo open in a second tab at `backend/planner/risk.py`.

---

## 0:00 – 0:30 · What this is

> "This is StormPilot, a weather-aware truck router. It compares three truck routes and checks the forecast at the hour the truck reaches each checkpoint, not the weather right now. It scores that weather with the assessment's risk and load rules, and recommends the safest route."

## 0:30 – 1:30 · Plan a trip

- Type a city in Origin to show autocomplete, then use an example chip.
- Set departure, load weight, and checkpoint spacing (10/25/50 mi).
- Click **Plan routes**.

> "One request does all the network work: truck routes from Valhalla with the load weight, then one batched Open-Meteo request for every checkpoint and the heatmap grid. Everything after this runs in the browser."

## 1:30 – 2:45 · Routes, checkpoints, recommendation

- Point at the three routes and the colored checkpoints.
- Hover a checkpoint: ETA, wind with gusts, rain, snow, and what drove the level.
- Read the recommendation sentence aloud.

> "The ranking follows the brief: fewest No Travel miles, then Severe miles, then High miles, then average risk, then travel time. The sentence names the rule that decided it."

- Click the route cards to select routes. Point at the miles-by-level bar on each card.

## 2:45 – 4:00 · Heatmap and Ghost Truck

- Press **Play** on the slider, then scrub by hand.

> "The heatmap is risk over the whole corridor, hour by hour, for 48 hours. All 49 hourly frames arrived with the plan, and the slider blends between hours on the GPU, so it never waits on the network."

> "The trucks show where each route's truck will be at that hour. You can watch a truck meet a storm, or slip past it. The strip below shows the same thing by mile. Hovering it highlights the checkpoint on the map."

## 4:00 – 5:15 · Storm Dodger

- Scroll to **Storm Dodger** and read the reason.
- Click a later cell on a stormy route.

> "This grid is every route times every departure hour for the next 24 hours, ranked with the same rules. Waiting counts as travel time, so a later departure only wins if it really avoids weather. Clicking a cell replays that departure: the trucks start later and the checkpoints recolor for that departure."

- Click "Back to the requested departure".

## 5:15 – 6:00 · Load what-if

> "The load rules only change at 30,000 and 40,000 pounds, so three brackets cover every weight exactly. This table shows when the load is what makes a route unsafe. For example, 47 mph wind is Severe for a light truck but No Travel above 30,000 pounds."

## 6:00 – 7:15 · Code tour

- `backend/planner/risk.py`: thresholds, edge-case decisions in the docstring, load rules, ranking key.
- `backend/planner/geo.py`: ETAs from per-section router times; checkpoints whose miles add up exactly.
- `backend/planner/planner.py`: one pass, then the recommendation, Storm Dodger, load brackets and heatmap frames.
- `frontend/src/components/MapView.tsx`: static layers versus time-dependent layers, which is why scrubbing stays smooth.
- Tests: `pytest` (71 backend tests, including every band edge and load rule) and `vitest`.

## 7:15 – 7:45 · Trade-offs and next steps

> "Next steps: driver hours of service in the ETAs, ensemble forecasts to show uncertainty, and a paid routing key so the public server's rate limits don't apply. Thanks for watching."
