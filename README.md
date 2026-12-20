# Storey

AI building recognition and interactive 3D floor management.

Upload anything that shows a building (photos, floor plans, PDF drawing sets, IFC, GLB/GLTF, OBJ). Storey identifies each file from its content, finds the floors, merges what several files say about the same building, and opens an interactive 3D workspace where every floor can be selected, hidden, isolated, renamed and given a category.

```
Upload ─▶ identify format ─▶ per-source analysis ─▶ fusion ─▶ floors + geometry ─▶ 3D workspace
            (magic bytes)     IFC · mesh · PDF ·      (ranked by
                              drawing · photo          source quality)
```

## What works without any keys

| Source | How floors are found | Result |
|---|---|---|
| IFC | `IfcBuildingStorey` elevations and names, geometry split per storey (IfcOpenShell) | Detected, original geometry |
| GLB / GLTF / OBJ | Named level nodes, otherwise a histogram of upward-facing slab area by height (trimesh) | Detected, original geometry cut into bands |
| PDF with text | Level titles and elevation marks read from the text layer (PyMuPDF) | Detected labels and elevations |
| Photo, scanned drawing | Needs the AI service (below) | Marked **unavailable** with the reason, never guessed |

Every floor is stored as **detected**, **estimated** or **confirmed** by the user, with its confidence and the evidence behind it. Estimated levels are shown in a review step before the workspace opens, and estimated geometry is drawn with dashed edges and labelled.

## AI service (optional)

Photos and scanned drawings are read by Claude vision (`claude-opus-5-5`) with structured output, plus classical facade-rhythm analysis (OpenCV) as a cross-check. To turn it on, set a key for the backend:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Without it the app says so on the upload page and on each affected file. Vision calls enable the API's server-side refusal fallback (`fallbacks: "default"`), so a request a safety classifier declines is retried on a fallback model instead of failing.

## Run it

The quickest way, on a Mac or Linux machine with Python 3.11+ and Node 20+:

```bash
./start.sh
```

It installs everything on the first run, builds the web app and opens http://localhost:8000. To read photos and scanned drawings, put `ANTHROPIC_API_KEY=...` in a file called `.env` next to `start.sh`.

For development, run the two parts separately:

Requirements: Python 3.11+, Node 20+.

```bash
# API and analysis worker (worker runs in-process by default)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Web app (proxies /api to :8000)
cd web
npm install
npm run dev
```

Open http://localhost:5173.

To serve the built web app from the API instead: `npm run build`, then start uvicorn with `STOREY_WEB_DIST=../web/dist`.

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/storey.db` | Any SQLAlchemy URL (Postgres for production) |
| `STORAGE_DIR` | `data/files` | Uploaded files and generated geometry |
| `ANTHROPIC_API_KEY` | unset | Enables photo and scanned-drawing analysis |
| `STOREY_VISION_MODEL` | `claude-opus-5-5` | Vision model |
| `STOREY_INLINE_WORKER` | `1` | Set `0` and run `python -m app.worker` separately |
| `STOREY_WEB_DIST` | unset | Serve the built web app |
| `STOREY_CORS` | `http://localhost:5173` | Comma-separated allowed origins |
| `STOREY_MAX_FILE_MB` | `200` | Upload size limit per file |

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest   # generates its own sample IFC, GLB and OBJ tower
```

To get those samples for trying the app by hand: `python tests/fixtures/make_samples.py <folder>`.

## Layout

```
backend/app/
  main.py            REST + SSE progress API
  pipeline.py        analysis run: stages, events, floor rebuild that keeps user edits
  worker.py          background worker
  db.py, storage.py  persistence
  analysis/
    identify.py      format detection from file content
    ifc.py           IFC storeys and per-storey geometry
    mesh.py          slab detection in GLB/GLTF/OBJ
    drawing.py       PDF text and drawing images
    photo.py         photo analysis (vision + facade rhythm)
    vision.py        Claude vision client and schema
    fusion.py        combines sources into one floor list
web/src/
  screens/           Upload, Processing, Workspace
  components/        Sidebar, InfoPanel
  three/             React Three Fiber scene, floor objects, reconstruction
```
