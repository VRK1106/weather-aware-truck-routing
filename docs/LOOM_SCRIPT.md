# Loom walkthrough script (target 7–8 minutes)

## Before you record

1. **Wake the API.** Open https://stormpilot.onrender.com about 5 minutes early and plan any trip once. The free Render API sleeps when idle, and the first plan can take 30–60 s.
2. **Pick a trip with weather.** Try the example chips and keep the one whose heatmap shows yellow, orange or red cells. If every route reads Severe 0 and High 0, that's fine: use the Moderate miles and the peak line, as described below.
3. **Set the form:** load 38,000 lb, checkpoint every 25 mi, departure now.
4. **Second tab:** the GitHub repo, open at `backend/planner/risk.py`.
5. **Screen:** full-screen browser, zoom 100%, close other tabs and notifications.

Lines in quotes are what to say. Bullets are what to do.

---

## 0:00 – 0:30 · Intro

> "Hi, I'm [your name]. This is StormPilot, my take on the weather-aware truck routing assessment. It's a React and Django app that compares three truck routes. It checks the weather forecast at the hour the truck actually reaches each checkpoint, not the weather right now. It scores that weather with the assessment's risk and load rules, and recommends the safest route, balanced against travel time."

## 0:30 – 1:20 · Plan a trip

- Click Origin, type "Kansas" to show the suggestions, then click an example chip instead.
- Point at departure, load weight, and the 10 / 25 / 50 mile checkpoint options.
- Click **Plan routes**.

> "When I plan, the Django API does all the network work in one request. It asks the Valhalla routing engine for truck routes using the load weight, and Valhalla usually gives alternatives. If it returns fewer than three distinct routes, I build the missing ones by routing through a detour point on each side of the main route. Then it fetches hourly forecasts from Open-Meteo for a grid along the whole trip, in batches, and caches them."

> "Everything you'll see next, including the slider, the departure grid and the load table, comes from that one response. Nothing else is fetched."

## 1:20 – 2:50 · Routes, checkpoints, recommendation

- Point at the three routes and the summary label on each one.

> "Each route is labelled on the map with distance, drive time, arrival time, miles at each risk level, and its worst weather: peak wind with gusts, plus rain and snow if there is any."

- Hover two or three checkpoints, including a yellow or orange one if there is one.

> "A checkpoint goes every 25 miles here. Each ETA comes from the router's own time for each road section, so slow city streets and fast interstates are both accounted for. The weather is the forecast at that ETA, interpolated from the four grid points around the checkpoint. The tooltip shows sustained wind, gusts, rain and snow, what set the level, and whether the load rule raised it."

- Read the recommendation box aloud. Point at the cards.

> "The ranking follows the brief: fewest Severe miles, then High miles, then lowest average risk, then shortest time. I put No Travel miles ahead of all of those, because No Travel is worse than Severe. The sentence names the rule that decided each comparison, so the pick is never a black box."

- **If the routes show Severe 0 and High 0:**

> "Today is fairly calm. High needs 35 mile-an-hour sustained wind or a quarter inch of rain an hour, so all three routes show zero Severe and High miles. That's why I also show Moderate miles and the peak readings: this route peaks at about 31 mph, just under the High line. Here the tie is broken by average risk, then by time."

## 2:50 – 4:10 · Heatmap and Ghost Truck

- Press **Play**, let it run a few seconds, then drag the slider by hand.

> "This is the weather heatmap along the trip corridor, for the next 48 hours. All 49 hourly frames came with the plan, and the slider blends between neighbouring hours, so it moves smoothly with no loading. The heatmap is drawn on the GPU with deck.gl, and each slider move costs only a few milliseconds of JavaScript."

> "The arrows are what I call Ghost Trucks. Each one sits where that route's truck will be at the slider's hour. So you can literally watch whether a truck drives into a band of weather or gets past it first."

- Hover the risk strip under the map.

> "This strip shows each route's risk by mile, with the truck's position as a marker. Hovering a segment highlights that checkpoint on the map."

## 4:10 – 5:20 · Storm Dodger

- Scroll the left panel to **Storm Dodger** and read its sentence.

> "Dispatchers don't only choose a road, they also choose when to leave. Storm Dodger scores every route at every departure hour over the next 24 hours, with the same ranking rules. Waiting counts as travel time, so a later departure only wins if it really avoids weather. The star marks the best option."

- Click a later cell, ideally one where a red or yellow route turns green.

> "If I click a cell, the map replays that departure. The trucks start later, and the checkpoints and strip recolor to show the risk at those new arrival times."

- Click **Back to the requested departure**.

## 5:20 – 6:00 · Load what-if

> "The load rules only change at 30,000 and 40,000 pounds. Above 30,000, wind of 45 to 54 mph becomes No Travel. Above 40,000, wind of 35 to 44 mph becomes Severe. So three brackets cover every possible weight exactly. This table shows each route's worst level in each bracket, and which route wins. It tells a dispatcher whether the load itself is what makes a route unsafe."

## 6:00 – 7:15 · Code tour (GitHub tab)

- `backend/planner/risk.py`

> "All the rules live in one pure module with no I/O. The brief's table shares edge values between bands, like 0.25 inches of rain. Every band includes its lower edge, so a value on an edge counts as the more dangerous band. No Travel uses the strict 'greater than' the brief wrote. Sustained wind sets the level, and gusts are shown for context. The ranking key implements the preference order directly."

- `backend/planner/geo.py`

> "This builds a timed route line from the router's per-section times. Checkpoints each cover half the distance to their neighbours, so their miles add up exactly to the route length. That's what makes 'Severe miles' exact."

- `backend/planner/planner.py` and `weather.py`

> "Weather comes from one grid shared by the heatmap and the checkpoints. That keeps each plan to about 200 forecast locations, within Open-Meteo's free limits. I found that limit the hard way when the first version hit it on the hosted server."

- `frontend/src/components/MapView.tsx`

> "On the frontend, map layers are split into static ones and time-dependent ones. Moving the slider only rebuilds the heatmap weights and three truck positions."

> "There are 73 backend tests, covering every band edge, the load rules, the ranking, the timing and the API, plus frontend tests for the timeline math."

## 7:15 – 7:45 · Limits and close

> "Known limits: ETAs don't yet include driver hours-of-service breaks, so on trips over 11 hours, real arrivals would be later. The forecast is a single model run, so there's no uncertainty shown. And it runs on free public services, so a burst of new trips can hit their rate limits. The app says so when that happens. Those are my next steps. The README documents every rule decision. Thanks for watching."
