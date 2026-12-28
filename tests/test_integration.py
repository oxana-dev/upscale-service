import io
import os
import time

import pytest
import requests
from PIL import Image

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_INTEGRATION") != "1",
    reason="set RUN_INTEGRATION=1 and start the stack (docker compose up)",
)


def test_upscale_end_to_end():
    base = os.environ.get("BASE_URL", "http://localhost:5000")

    with open("lama_300px.png", "rb") as f:
        r = requests.post(
            f"{base}/upscale",
            files={"file": ("lama_300px.png", f)},
            timeout=10,
        )
    assert r.status_code == 202, r.text
    task_id = r.json()["task_id"]

    for _ in range(60):
        s = requests.get(f"{base}/tasks/{task_id}", timeout=10).json()
        if s["status"] == "completed":
            break
        assert s["status"] != "failed", s
        time.sleep(2)
    else:
        pytest.fail("task did not complete in time")

    img = requests.get(f"{base}{s['url']}", timeout=10).content
    im = Image.open(io.BytesIO(img))
    assert im.size == (514, 600)