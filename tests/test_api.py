import base64
import io
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image


def _make_image_bytes(size=(32, 32)):
    img = Image.new("RGB", size, color=(200, 100, 50))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

@pytest.fixture
def client():
    """Reload app, then patch its redis_client."""
    import importlib

    import app as app_module

    importlib.reload(app_module)
    app_module.app.config["TESTING"] = True

    with patch("app.redis_client") as mock_rc:
        with app_module.app.test_client() as c:
            yield c, mock_rc

# ---------- /upscale ----------

def test_upscale_requires_file(client):
    c, _ = client
    r = c.post("/upscale", data={}, content_type="multipart/form-data")
    assert r.status_code == 400


def test_upscale_rejects_bad_extension(client):
    c, _ = client
    r = c.post(
        "/upscale",
        data={"file": (io.BytesIO(b"abc"), "evil.exe")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 400


def test_upscale_returns_task_id(client):
    c, _ = client
    with patch("tasks.upscale_task.delay") as mock_delay:
        mock_delay.return_value = MagicMock(id="task-123")
        r = c.post(
            "/upscale",
            data={"file": (io.BytesIO(_make_image_bytes()), "lama.png")},
            content_type="multipart/form-data",
        )
    assert r.status_code == 202
    assert r.get_json()["task_id"] == "task-123"
    mock_delay.assert_called_once()


# ---------- /tasks/<id> ----------

@pytest.mark.parametrize(
    "state,expected_status,http",
    [
        ("PENDING", "pending", 200),
        ("STARTED", "processing", 200),
    ],
)
def test_task_non_terminal_states(client, state, expected_status, http):
    c, _ = client
    with patch("tasks.upscale_task.AsyncResult") as ar:
        ar.return_value = MagicMock(state=state)
        r = c.get("/tasks/abc")
    assert r.status_code == http
    assert r.get_json()["status"] == expected_status


def test_task_completed(client):
    c, _ = client
    with patch("tasks.upscale_task.AsyncResult") as ar:
        inst = MagicMock(state="SUCCESS")
        inst.result = {"file": "abc.png", "original": "lama.png"}
        ar.return_value = inst
        r = c.get("/tasks/abc")
    body = r.get_json()
    assert r.status_code == 200
    assert body["status"] == "completed"
    assert body["file"] == "abc.png"
    assert body["url"] == "/processed/abc.png"


def test_task_failed(client):
    c, _ = client
    with patch("tasks.upscale_task.AsyncResult") as ar:
        inst = MagicMock(state="FAILURE")
        inst.info = "boom"
        ar.return_value = inst
        r = c.get("/tasks/abc")
    assert r.status_code == 500
    assert r.get_json()["status"] == "failed"


# ---------- /processed/<file> ----------

def test_processed_not_found(client):
    c, mock_rc = client
    mock_rc.get.return_value = None
    r = c.get("/processed/missing.png")
    assert r.status_code == 404


def test_processed_returns_png(client):
    c, mock_rc = client
    png_bytes = _make_image_bytes()
    mock_rc.get.return_value = base64.b64encode(png_bytes).decode("utf-8")
    r = c.get("/processed/abc.png")
    assert r.status_code == 200
    assert r.mimetype == "image/png"
    assert r.data == png_bytes