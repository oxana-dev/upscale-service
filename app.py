import base64
import io

import redis
from flask import Flask, jsonify, request, send_file

from tasks import REDIS_URL, celery_app, upscale_task

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB

redis_client = redis.from_url(REDIS_URL)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "bmp"}


def _allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/upscale", methods=["POST"])
def upscale_route():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if file.filename == "" or not _allowed(file.filename):
        return jsonify({"error": "Invalid file"}), 400

    image_bytes = file.read()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    task = upscale_task.delay(image_b64, file.filename)
    return jsonify({"task_id": task.id}), 202


@app.route("/tasks/<task_id>", methods=["GET"])
def task_status(task_id):
    task = celery_app.AsyncResult(task_id)

    if task.state == "PENDING":
        return jsonify({"task_id": task_id, "status": "pending"})
    if task.state == "STARTED":
        return jsonify({"task_id": task_id, "status": "processing"})
    if task.state == "SUCCESS":
        result = task.result
        return jsonify({
            "task_id": task_id,
            "status": "completed",
            "file": result["file"],
            "url": f"/processed/{result['file']}",
        })
    if task.state == "FAILURE":
        return jsonify({
            "task_id": task_id,
            "status": "failed",
            "error": str(task.info),
        }), 500

    return jsonify({"task_id": task_id, "status": task.state})


@app.route("/processed/<path:filename>", methods=["GET"])
def get_processed(filename):
    task_id = filename.rsplit(".", 1)[0]
    out_b64 = redis_client.get(f"result:{task_id}")
    if out_b64 is None:
        return jsonify({"error": "File not found or expired"}), 404

    out_bytes = base64.b64decode(out_b64)
    return send_file(
        io.BytesIO(out_bytes),
        mimetype="image/png",
        as_attachment=False,
        download_name=filename,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)