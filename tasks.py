import base64
import io
import os

import cv2
import numpy as np
import redis
from celery import Celery

from upscale import upscale

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
MODEL_PATH = os.environ.get("MODEL_PATH", "EDSR_x2.pb")

celery_app = Celery("upscale_tasks", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    result_expires=3600,
)

redis_client = redis.from_url(REDIS_URL)


def _upscale_bytes(image_bytes: bytes) -> bytes:
    """In-memory upscale: bytes in, bytes out. No disk IO."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)

    tmp_in = ".__in__.png"
    tmp_out = ".__out__.png"
    # Upstream upscale() takes paths; write to in-memory buffers via temp files is
    # still disk IO — so we call the singleton scaler directly.
    from upscale import _get_scaler
    scaler = _get_scaler(MODEL_PATH)
    result = scaler.upsample(image)
    ok, encoded = cv2.imencode(".png", result)
    if not ok:
        raise RuntimeError("Failed to encode PNG")
    return encoded.tobytes()


@celery_app.task(bind=True)
def upscale_task(self, image_b64: str, original_filename: str):
    image_bytes = base64.b64decode(image_b64)
    out_bytes = _upscale_bytes(image_bytes)
    out_b64 = base64.b64encode(out_bytes).decode("utf-8")

    file_name = f"{self.request.id}.png"
    redis_client.setex(f"result:{self.request.id}", 3600, out_b64)

    return {"file": file_name, "original": original_filename}