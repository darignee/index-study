import os
import uuid

from flask import current_app
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {
    "pdf", "doc", "docx", "ppt", "pptx", "txt", "md", "csv",
    "png", "jpg", "jpeg", "gif", "webp", "zip", "xlsx",
}


def upload_root() -> str:
    configured = current_app.config.get("UPLOAD_FOLDER")
    if configured:
        return configured
    return os.path.join(current_app.instance_path, "uploads")


def upload_folder(course_id: int) -> str:
    folder = os.path.join(upload_root(), str(course_id))
    os.makedirs(folder, exist_ok=True)
    return folder


def save_upload(file_storage, course_id: int) -> tuple[str, str]:
    """Store an uploaded file and return (original name, stored name)."""
    original = secure_filename(file_storage.filename or "")
    if not original or "." not in original:
        raise ValueError("Please choose a file with a valid extension.")

    extension = original.rsplit(".", 1)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError(
            "That file type is not supported. Try PDF, Office, text, image or zip files."
        )

    stored = f"{uuid.uuid4().hex}.{extension}"
    file_storage.save(os.path.join(upload_folder(course_id), stored))
    return original, stored


def delete_upload(course_id: int, stored_name: str | None) -> None:
    if not stored_name:
        return
    path = os.path.join(upload_folder(course_id), stored_name)
    if os.path.exists(path):
        os.remove(path)
