import os
import hashlib
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

ROOT = Path(__file__).resolve().parent
STORE = Path(os.getenv("DOCUMENTS_DIR", str(ROOT / "docs_store")))
KEY_FILE = ROOT / ".documents.key"
MAX_SIZE = 5 * 1024 * 1024

TYPES = {
    "text/plain": (".txt",),
    "application/pdf": (".pdf",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
    "image/webp": (".webp",),
}


class DocumentError(ValueError):
    """Document validation, encryption, storage, or integrity error."""


def _cipher():
    STORE.mkdir(parents=True, exist_ok=True)

    if not KEY_FILE.exists():
        try:
            fd = os.open(
                str(KEY_FILE),
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
        except FileExistsError:
            pass

    try:
        os.chmod(KEY_FILE, 0o600)
        return Fernet(KEY_FILE.read_bytes())
    except Exception as exc:
        raise DocumentError("Document encryption key unavailable") from exc


def validate_content(data: bytes, content_type: str):
    if not isinstance(data, bytes) or not data:
        raise DocumentError("Empty or invalid document")

    if len(data) > MAX_SIZE:
        raise DocumentError("Maximum document size is 5 MB")

    if content_type not in TYPES:
        raise DocumentError("Unsupported document type")

    valid = False

    if content_type == "application/pdf":
        valid = data.startswith(b"%PDF-")
    elif content_type == "image/jpeg":
        valid = data.startswith(b"\xff\xd8\xff")
    elif content_type == "image/png":
        valid = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif content_type == "image/webp":
        valid = (
            len(data) >= 12
            and data.startswith(b"RIFF")
            and data[8:12] == b"WEBP"
        )
    elif content_type == "text/plain":
        try:
            text = data.decode("utf-8")
            valid = "\x00" not in text
        except UnicodeDecodeError:
            valid = False

    if not valid:
        raise DocumentError("File content does not match declared type")


def save(data: bytes, stored_name: str):
    if not isinstance(stored_name, str) or not stored_name.isalnum():
        raise DocumentError("Invalid storage name")

    if not data or len(data) > MAX_SIZE:
        raise DocumentError("Invalid document size")

    STORE.mkdir(parents=True, exist_ok=True)
    path = STORE / stored_name

    if path.exists():
        raise DocumentError("Document storage name already exists")

    digest = hashlib.sha256(data).hexdigest()
    encrypted = _cipher().encrypt(data)
    temp_path = None

    try:
        fd, temp_name = tempfile.mkstemp(prefix=".document-", dir=STORE)
        temp_path = Path(temp_name)

        with os.fdopen(fd, "wb") as f:
            f.write(encrypted)
            f.flush()
            os.fsync(f.fileno())

        os.chmod(temp_path, 0o600)
        os.replace(temp_path, path)
        return digest

    except Exception as exc:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        if isinstance(exc, DocumentError):
            raise
        raise DocumentError("Document could not be stored") from exc


def delete(stored_name: str):
    if not isinstance(stored_name, str) or not stored_name.isalnum():
        raise DocumentError("Invalid storage name")

    (STORE / stored_name).unlink(missing_ok=True)


def load(stored_name: str, expected_sha256: str):
    if not isinstance(stored_name, str) or not stored_name.isalnum():
        raise DocumentError("Invalid storage name")

    try:
        encrypted = (STORE / stored_name).read_bytes()
        data = _cipher().decrypt(encrypted)
    except (OSError, InvalidToken, ValueError) as exc:
        raise DocumentError("Document unavailable or decryption failed") from exc
    except Exception as exc:
        raise DocumentError("Document storage error") from exc

    actual = hashlib.sha256(data).hexdigest()

    if not isinstance(expected_sha256, str) or actual != expected_sha256:
        raise DocumentError("Document integrity check failed")

    return data
