# upscale-service

Image upscaling API based on Flask + Celery + OpenCV `dnn_superres` (EDSR x2).

The service accepts an image, queues an upscale job in Celery, and serves the
processed image when the job is done.

## Project Structure 

```text
upscale_service/
├── tests/
    └── test_api.py
├── .gitignore
├── app.py                  # Flask routes
├── docker-compose.yml
├── Dockerfile
├── EDSR_x2.pb              # EDSR model
├── lama_300px.png          # sample image
├── lama_600px.png          # sample output image (600x600), produced by the service
├── README.md
├── requirements.txt
├── requirements-service.txt
├── tasks.py                # Celery tasks + model singleton
└── upscale.py              # Modified upscale function (loaded only once)
```

## Branches

| Branch                    | Purpose                                                                              |
|---------------------------|--------------------------------------------------------------------------------------|
| `main`                    | Base task. `upscale()` re-reads `EDSR_x2.pb` on every call; uploads/outputs on disk. |
| `feature/model-singleton` | Model loaded once per worker process.                                                |
| `feature/no-disk`         | Singleton + no image files on disk (Base64 + Redis).                                 |
| `feature/docker`          | No-disk service containerized via Docker Compose.                                    |
| `feature/tests`           | **(this branch)** No-disk + Docker **plus** the pytest suite.                        |

Branches are chained: each branch contains all improvements from the branches above it.                                            |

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

## Tests

```bash
pytest -q
```

The suite covers:

- `POST /upscale` — missing file, invalid extension, successful enqueue
- `GET /tasks/<id>` — `pending`, `processing`, `completed`, `failed`
- `GET /processed/<file>` — 404 when missing, 200 + PNG body when present

Redis and the Celery task are mocked; no external services are required to run
the tests.

## License

This project is provided as-is for educational purposes.