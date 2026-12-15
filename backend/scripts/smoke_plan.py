"""Live end-to-end check: plan one real trip through the real APIs.

Usage (from backend/):
    python scripts/smoke_plan.py                 # Dallas -> Denver, 38,000 lb
    python scripts/smoke_plan.py 30.27 -97.74 29.42 -98.49 20000
"""

import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.test import Client  # noqa: E402

args = [float(a) for a in sys.argv[1:]]
olat, olon, dlat, dlon, weight = (args + [32.7767, -96.797, 39.7392, -104.9903, 38000][len(args):])[:5]
body = {
    "origin": {"lat": olat, "lon": olon, "label": "Origin"},
    "destination": {"lat": dlat, "lon": dlon, "label": "Destination"},
    "departure": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)).isoformat(),
    "weight_lb": weight,
    "interval_mi": 25,
}
start = time.time()
resp = Client(HTTP_HOST="localhost").post("/api/plan", json.dumps(body), content_type="application/json")
print(f"HTTP {resp.status_code} in {time.time() - start:.1f}s, {len(resp.content):,} bytes")
data = resp.json()
if resp.status_code != 200:
    sys.exit(data)
for r in data["routes"]:
    s = r["summary"]
    print(f"{r['name']} ({r['source']}): {s['distance_mi']} mi, {s['duration_h']} h, "
          f"severe {s['severe_mi']} mi, high {s['high_mi']} mi, avg {s['avg_risk']}, {len(r['checkpoints'])} checkpoints")
print("Recommendation:", data["recommendation"]["reason"])
print("Storm Dodger:", data["dodger"]["reason"])
print("Heatmap:", len(data["heatmap"]["cells"]), "cells x", len(data["heatmap"]["frames"]), "hours")
for w in data["warnings"]:
    print("Warning:", w)
