# FIRECTOR — by ASTROARMONIA

**Complete website project — 5 December 2026; fire-candidate screening update**

This package contains all the files needed to run the current FIRECTOR website locally or deploy it to the existing Render service. It includes the latest December update (no Sentinel-3C; Sentinel-3A/B checks and independent VIIRS/MODIS loading; cached snapshots; Google discovery endpoints), plus conservative fire-candidate screening.

## Start on your Mac in VS Code

1. Unzip the file, then open the **FIRECTOR-FIRE-SCREENING-2026-12-05** folder in VS Code (File > Open Folder).
2. Copy your existing private **.env** file into this folder. Or copy `.env.example` to `.env` and replace the placeholder with your own NASA FIRMS MAP_KEY. This is required for VIIRS and MODIS observations. Never share or upload `.env`.
3. In VS Code, choose Terminal > New Terminal and paste these commands, **one line at a time**:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python3 -m pip install -r requirements.txt
   python3 -m uvicorn world_server:app --port 9100
   ```

4. Open **http://127.0.0.1:9100** in your browser.
5. If port 9100 is busy, stop the other server with Control+C in its terminal, or start with `--port 9200` and open http://127.0.0.1:9200.
6. To stop the server, press **Control+C**.

You can alternatively open `start-mac.command` on macOS, if script execution is permitted.

## Update your public website

Your existing GitHub repository is **https://github.com/c7dsc57nvn-lab/FIRECTOR-by-ASTROARMONIA**. You must upload the **files inside this folder** to the **repository root**, *not* upload the outer folder or the ZIP itself. Keep `.env`, `.venv`, and `.firector-cache` private. The repo's `index.html`, `server.py`, `world_server.py`, `sentinel3.py`, `requirements.txt` and `render.yaml` must appear together at the top level.

Commit the changes to the **main** branch. Render's service URL is **https://firector-astroarmonia.onrender.com/**. Check https://dashboard.render.com/web/srv-dbsc6bek1f9s738sejdg and use **Manual Deploy > Deploy latest commit** only if it does not deploy automatically. Keep your `NASA_FIRMS_KEY` stored in **Render > Environment Variables**, not in GitHub files.

## Google search visibility

The site exposes `/robots.txt` and `/sitemap.xml` and includes search metadata. In Google Search Console (https://search.google.com/search-console/) add `https://firector-astroarmonia.onrender.com/`, verify your ownership, and submit `sitemap.xml`. Google's HTML-tag verification method requires adding **Google's exact verification meta tag** to the HTML and redeploying. None of these steps guarantees indexing, a top ranking, or appearing immediately when somebody types "firector".

## What's included

- `index.html` — full browser dashboard, interactive map and controls.
- `server.py` — FastAPI website and Sentinel-2 catalogue API.
- `world_server.py` — VIIRS/MODIS retrieval, Fire Fusion, source-state APIs, Meteosat, weather-based risk areas, cached observations, Google discovery routes.
- `sentinel3.py` — Sentinel-3A/3B catalogue and evidence endpoints, FRP history, night filter, optional imagery links where providers expose them. Sentinel-3C has been removed.
- `industrial_heat_sources.csv` — optional curated heat-source review watchlist (2 industrial sites in Vasiliko; edit and restart to add others).
- `requirements.txt` — Python packages needed for this version.
- `render.yaml` — Render free-tier service blueprint settings.
- `.env.example` — placeholder, no secret API key.
- `.gitignore` — excludes private/local artifacts from Git.
- `assets/firector-logo.png` — optional logo artwork; not automatically used by the current HTML header.
- `test_*.py`, `evaluate_fusion.py`, `review_pairs_TEMPLATE.csv` — automated checks and evaluation tools.

Run the 47 local automated tests with:

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

## Important limitations

- FIRECTOR is a **research prototype**. Hotspots are not confirmed active wildfires; do not use it to decide if an area is safe or for emergency dispatch.
- Fire Fusion groupings are provisional and not independently validated. Sentinel-3A/B advertised layers do not establish recent FRP detections or prove duplicate fire observations.
- Local snapshots are temporary and can grow or disappear; free Render service storage is not persistent across redeployments. The first worldwide NASA download can still be slow.
- GWIS Burned Earth overlays and remote satellite map services can be unavailable or incomplete.
- This bundle does **not** contain a NASA key or an automatically verified Google Search Console ownership token.


## December 5, 2026 startup compatibility fix

This version uses FastAPI's ASGI lifespan interface instead of the removed
`app.add_event_handler` method. It supports the current FastAPI/Starlette API.
If you already installed packages in `.venv`, you do not need to reinstall them.
Restart with `source .venv/bin/activate` and
`python3 -m uvicorn world_server:app --port 9100`.


## Fire-candidate screening (December 2026)

The default map shows **screened possible-fire candidates**, not all thermal hotspots.
The **Show all thermal detections (including review)** switch reveals all observations,
including NASA non-vegetation type flags, uncertain single detections, and watchlisted
industrial vicinity detections, in grey dashed markers. Nothing is permanently deleted.

- NASA `type` is used **only when supplied**; NRT feeds often omit classification.
- Low confidence and single observations are sent to review, not declared false.
- Independent-source agreement or multiple compatible pixels increases screening confidence but does not prove a wildfire.
- `industrial_heat_sources.csv` contains two documented Vasiliko facilities. Near-site detections are **review-only**, not automatically called false. The radius is indicative, not a safety boundary. To modify watchlist, edit this CSV and restart the app.
- Real fires can happen close to industrial sites. Always use **Show all thermal detections** for complete NASA observations and consult official fire services.
- `/api/world/summary` now includes `screening_counts` and `screened_event_count`, and `/api/world/map?include_review=true` returns all detections.
- Data is still unvalidated and unsuitable for emergency response. There is no perfect way to distinguish wildfire from industrial heat using temperature or FRP alone.

No new API key or third-party dependency is required. Preserve your private `.env` separately, never commit it.


## Google Search Console verification — included (5 December 2026)

The project includes `google07be8a8a7fd19d85.html` and a matching FastAPI
route in `server.py`. After deploying all project files to the repository root,
visit:

https://firector-astroarmonia.onrender.com/google07be8a8a7fd19d85.html

The page must display exactly: `google-site-verification: google07be8a8a7fd19d85.html`

Then select **Verify** in Google Search Console. Next, inspect the site's
homepage URL and request indexing. Submit this sitemap:

https://firector-astroarmonia.onrender.com/sitemap.xml

A successful ownership verification does not guarantee Google indexing or
ranking. Your public Render service will only update after you commit the
source files and Render deploys that new commit. Do not upload `.env` or `.venv`.

### Running locally without the old Uvicorn error

Open a terminal in this project's folder, then run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m uvicorn world_server:app --port 9100
```

For satellite feeds, create a private `.env` file containing
`NASA_FIRMS_KEY=YOUR_OWN_KEY`. `.env.example` is just a template and is safe
for GitHub. Avoid uploading observations or local snapshot files to GitHub.
