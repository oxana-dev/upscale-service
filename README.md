# upscale-service

Image upscaling API based on Flask + Celery + OpenCV `dnn_superres` (EDSR x2).

The service accepts an image, queues an upscale job in Celery, and serves the
processed image when the job is done.

## Project Structure 

```text
upscale_service/
├── .gitignore
├── app.py                  # Flask routes
├── EDSR_x2.pb              # EDSR x2 model (TensorFlow .pb)
├── lama_300px.png          # sample input image (300x300)
├── lama_600px.png          # sample output image (600x600), produced by the service
├── README.md
├── requirements.txt
├── requirements-service.txt
├── tasks.py                # Celery tasks
└── upscale.py              # upscale() - reads EDSR_x2.pb on every call
```

## Branches

| Branch                    | Purpose                                                                                               |
|---------------------------|-------------------------------------------------------------------------------------------------------|
| `main`                    | Base task. `upscale()` re-reads `EDSR_x2.pb` on every call; uploads and outputs on disk.              |
| `feature/model-singleton` | `EDSR_x2.pb` is read only once per worker process.                                                    |
| `feature/no-disk`         | **(this branch)** Model singleton **plus** no image files on disk: Base64 upload, Redis result store. |
                                                          |

Branches are chained: each branch contains all improvements from the branches above it.

## What changes in this branch

- **No files are written to disk.** `/upscale` reads the upload into memory and
  sends it to Celery as a Base64 string. `tasks.py` decodes it, runs the
  cached `DnnSuperResImpl` (from `upscale._get_scaler`), and stores the PNG
  output as Base64 in Redis under `result:<task_id>` with a 1-hour TTL.
  `/processed/<file>` streams the decoded bytes back.
- **`uploads/` and `processed/` are never created or touched.**
- **Model loaded once** — inherited from `feature/model-singleton`; the
  singleton is `upscale._get_scaler()`, thread-safe, cached per worker
  process.
- **File naming** — the processed file is named after the Celery task id, so
  the URL is always `/processed/<task_id>.png`.

## Getting Started

### Prerequisites

- Python 3.10+ (tested on 3.14)
- Redis 7+ (via Docker or local install)
- `opencv-contrib-python==4.10.0.84` — OpenCV 5.x is not supported: the
TensorFlow `.pb` importer was removed, so `readModel('EDSR_x2.pb')` fails
with `model_proto.has_graph()`. Keep OpenCV on the 4.x line.

### Installation

1. Clone the repository and navigate into it:

   ```bash
   git clone git@github.com:oxana-dev/upscale-service.git
   cd upscale-service
   ```

2. Create and activate a virtual environment:

    ```bash
    python -m venv .venv
    source .venv/bin/activate   # On Windows: .\.venv\Scripts\activate.ps1
   ```
   
3. Install dependencies:

    ```bash
    pip install -r requirements.txt -r requirements-service.txt
    ```
## Run locally

Three terminals, all started from the repository root:

```bash
# Terminal 1 - Redis
docker run --rm -p 6379:6379 redis:7-alpine

# Terminal 2 - Celery worker
celery -A tasks.celery_app worker --loglevel=info --concurrency=1 --pool=solo

# Terminal 3 - Flask
python app.py
```

On Windows the Celery worker requires `--pool=solo` (or `--pool=threads`);
the default `prefork` pool does not work.

## Routes

| Method | Path                | Description                                           |
|--------|---------------------|-------------------------------------------------------|
| POST   | `/upscale`          | multipart form field `file` -> `{ "task_id": "..." }` |
| GET    | `/tasks/<task_id>`  | task status, plus `file` and `url` when completed     |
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
curl http://localhost:5000/tasks/<id>
# -> {"task_id":"<id>","status":"completed","file":"<uuid>.png","url":"/processed/<uuid>.png"}

# 3. download the processed image
curl -o lama_600px.png http://localhost:5000/processed/<uuid>.png

# 4. verify the result is twice as large
python -c "from PIL import Image; print(Image.open('lama_600px.png').size)"
# -> (600, 600)
```

The processed image can also be opened directly in a browser at
`http://localhost:5000/processed/<uuid>.png`.

## Singleton check

```bash
python -c "import time, upscale as up; t=time.perf_counter(); up.upscale('lama_300px.png','out_a.png'); a=time.perf_counter()-t; i=id(up._scaler); t=time.perf_counter(); up.upscale('lama_300px.png','out_b.png'); b=time.perf_counter()-t; assert id(up._scaler)==i; print(f'first={a:.3f}s second={b:.3f}s'); assert b<a; print('OK: model loaded once')"
```

Expected:

```
first=12.0xx s  second=9.0xx s
OK: model loaded once
```

The second call is noticeably faster because the model object is reused.

## License

This project is provided as-is for educational purposes.