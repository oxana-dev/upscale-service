import os
import uuid

from celery import Celery

from upscale import upscale

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
MODEL_PATH = os.environ.get("MODEL_PATH", "EDSR_x2.pb")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "uploads")
PROCESSED_DIR = os.environ.get("PROCESSED_DIR", "processed")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)

celery_app = Celery("upscale_tasks", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    result_expires=3600,
)


@celery_app.task(bind=True)
def upscale_task(self, input_path: str, original_filename: str):
    """
    Base task: reads image from disk, writes result to disk.
    Calls upscale() which reloads the model on every call (base behavior).
    """
    out_name = f"{uuid.uuid4().hex}.png"
    output_path = os.path.join(PROCESSED_DIR, out_name)

    upscale(input_path, output_path, model_path=MODEL_PATH)

    return {
        "file": out_name,
        "original": original_filename,
        "path": output_path,
    }