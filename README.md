# upscale-service

Image upscaling API based on Flask + Celery + OpenCV `dnn_superres` (EDSR x2).

The service accepts an image, queues an upscale job in Celery, and serves the
processed image when the job is done. All image data travels in memory —
Base64 upload, Redis result store — no files are written to disk.

## Tech Stack

- Python 3.10+ (tested on 3.14)
- Flask 3
- Celery 5 + Redis
- OpenCV `dnn_superres` (`opencv-contrib-python==4.10.0.84`) — OpenCV 5.x
  is **not** supported: the TensorFlow `.pb` importer was removed, so
  `readModel('EDSR_x2.pb')` fails with `model_proto.has_graph()`. Keep OpenCV
  on the 4.x line.
- NumPy (version depends on Python: see `requirements.txt`)
- Docker Desktop (for the recommended way to run)

## Project Structure 

```text
upscale-service/
├── tests/
│   ├── test_api.py
│   └── test_integration.py
├── .gitignore
├── app.py                  # Flask routes; uses celery_app.AsyncResult
├── check_singleton.py      # smoke check for model caching
├── docker-compose.yml
├── Dockerfile
├── EDSR_x2.pb              # EDSR model
├── lama_300px.png          # sample input image (257x300)
├── lama_600px.png          # sample output image (514x600), produced by the service
├── README.md
├── requirements.txt
├── tasks.py                # Celery tasks
└── upscale.py              # Upscale function; model cached in a thread-safe singleton
```

## Prerequisites

- Python 3.10+ (tested on 3.14)
- Docker Desktop

## Getting Started

### Step 1. Clone the repository and navigate into it:

   ```bash
   git clone git@github.com:oxana-dev/upscale-service.git
   cd upscale-service
   ```

---

### Step 2 (Mode A) — Docker Compose (recommended)

The whole stack (Flask + Celery worker + Redis) runs with Docker Compose:

```bash
docker compose up --build -d
```

Check the logs:

```bash
docker compose logs --tail=50 web worker
```

Wait for `celery@... ready.` in the worker log, then the API is available
on `http://localhost:5000`.

Shutdown:

```bash
docker compose down
```

Notes:

- The image uses `python:3.12-slim`, so `numpy==1.26.4` resolves from wheels
  without a compiler.
- Celery uses the default `prefork` pool inside the container (Linux); no
  `--pool=solo` is needed.
- `EDSR_x2.pb` and `lama_300px.png` are baked into the image by `COPY . .`.
- The Redis result store uses the same `result:<task_id>` keys with a 1-hour TTL.

---

### Step 2 (Mode B) — Run locally (optional, for development)

#### Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate   # On Windows: .\.venv\Scripts\activate.ps1
```
   
#### Install dependencies:

```bash
pip install -r requirements.txt
```

#### Local run
Faster iteration than rebuilding the image. Redis is still started via Docker.

```bash
# Terminal 1 — Redis
docker run --rm -p 6379:6379 redis:7-alpine

# Terminal 2 — Celery worker
celery -A tasks.celery_app worker --loglevel=info --concurrency=1 --pool=solo

# Terminal 3 — Flask
python app.py
```

On Windows the worker requires `--pool=solo` (or `--pool=threads`); inside
Docker it does not.

## Routes

| Method | Path                   | Description                                           |
|--------|------------------------|-------------------------------------------------------|
| POST   | `/upscale`             | multipart form field `file` -> `{ "task_id": "..." }` |
| GET    | `/tasks/<task_id>`     | task status, plus `file` and `url` when completed     |
| GET    | `/processed/<file>` | returns the processed image                           |

Task states returned by `/tasks/<task_id>`:

- `pending` — queued, not picked up yet
- `processing` — worker started the task
- `completed` — response contains `file` and `url`
- `failed` — response contains `error`

## Manual smoke test

```bash
# 1. submit the sample image
curl -X POST -F "file=@lama_300px.png" http://localhost:5000/upscale
# -> {"task_id": "<id>"}

# 2. poll the task status until it reports "completed"
curl http://localhost:5000/tasks/<task_id>
# -> {"task_id":"<task_id>","status":"completed","file":"<task_id>.png","url":"/processed/<task_id>.png"}

# 3. download the processed image
curl -o lama_600px.png http://localhost:5000/processed/<task_id>.png

# 4. verify the result is twice as large
python -c "from PIL import Image; print(Image.open('lama_600px.png').size)"
# -> (514, 600)
```

The processed image can also be opened directly in a browser at
`http://localhost:5000/processed/<task_id>.png`.

## Singleton check

```bash
python check_singleton.py
```

Example output (times depend on CPU, image size and OpenCV build):

```
first=15.3xx s  second=11.5xx s
OK: model loaded once
```

The script asserts that:

- the `_scaler` object is the same on both calls (`id(_scaler)` unchanged), and
- the second call is faster than the first (`second < first`).

The second call is faster because the model object is reused.

## Tests

Unit tests (Redis and Celery are mocked — no external services required):

```bash
pytest -q
```
Expected: **9 passed**, 1 skipped.

The suite covers:

- `POST /upscale` — missing file, invalid extension, successful enqueue
- `GET /tasks/<id>` — `pending`, `processing`, `completed`, `failed`
- `GET /processed/<file>` — 404 when missing, 200 + PNG body when present

Integration test (needs the Docker stack running):

```bash
docker compose up --build -d
# wait for "celery@... ready." in worker log
RUN_INTEGRATION=1 pytest -q
docker compose down
```

Expected: **10 passed** (9 unit + 1 integration). The integration test
runs the full pipeline: POST an image → wait for Celery → download the result
→ verify the output size is `(514, 600)`.

## License

This project is provided as-is for educational purposes.