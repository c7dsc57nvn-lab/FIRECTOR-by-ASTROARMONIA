# FIRECTOR loading screen update — 5 December 2026

The full project includes the user-supplied FIRECTOR logo and a status-driven initial loading overlay. The bar is based on actual API responses from NASA VIIRS/MODIS feed-status, Sentinel-3 A/B catalogue status, Meteosat WMS status, and initial map snapshot. Sentinel-2 is an on-demand catalogue, not a global live feed.

The loading screen times out after 55 seconds. Missing services are marked unavailable and the site remains accessible. A green check only indicates feed availability, **not verified wildfire detection**. The app still fetches/retries feeds in the background.

Put all files inside this folder into your repository root, not in an additional nested directory. Keep NASA_FIRMS_KEY in Render environment variables; never commit .env or .venv. Run locally with `python3 -m uvicorn world_server:app --port 9100`.
