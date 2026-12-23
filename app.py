import os
import uuid

from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename

from tasks import upscale_task, UPLOAD_DIR, PROCESSED_DIR

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB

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

    safe_name = secure_filename(file.filename)
    in_name = f"{uuid.uuid4().hex}_{safe_name}"
    input_path = os.path.join(UPLOAD_DIR, in_name)
    file.save(input_path)

    task = upscale_task.delay(input_path, safe_name)
    return jsonify({"task_id": task.id}), 202


@app.route("/tasks/<task_id>", methods=["GET"])
def task_status(task_id):
    task = upscale_task.AsyncResult(task_id)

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
    return send_from_directory(PROCESSED_DIR, filename, as_attachment=False)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)