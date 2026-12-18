"""Real off-chain file storage for the blockchain parts: IPFS (default) and MinIO / any S3-compatible server (optional).

The blockchain keeps only the pointer (CID or minio:// URL) and the SHA-256 of the file. The file lives here. On every read
the bytes are hashed again and compared with the hash stored on the ledger, so a changed file is detected.

Settings (environment):
  STORAGE_BACKEND = auto (default: IPFS if reachable, else MinIO) | ipfs | minio
  IPFS_API        = http://127.0.0.1:5001
  MINIO_ENDPOINT (host:port), MINIO_ACCESS_KEY, MINIO_SECRET_KEY, MINIO_BUCKET (default healthcare-records), MINIO_SECURE (0/1)
MinIO is optional: if MINIO_ENDPOINT is not set it is reported as "not configured" and IPFS is used.
"""
import hashlib
import io
import os

import requests

TIMEOUT = 15
MAX_BYTES = 5 * 1024 * 1024


class StorageError(Exception):
    pass


def ipfs_api():
    return os.environ.get("IPFS_API", "http://127.0.0.1:5001").rstrip("/")


def ipfs_health():
    try:
        r = requests.post(ipfs_api() + "/api/v0/version", timeout=3)
        r.raise_for_status()
        return {"configured": True, "healthy": True, "version": r.json().get("Version"), "endpoint": ipfs_api()}
    except Exception as exc:
        return {"configured": True, "healthy": False, "version": None, "endpoint": ipfs_api(), "error": str(exc)[:120]}


def _minio_client():
    ep = os.environ.get("MINIO_ENDPOINT")
    if not ep:
        return None
    try:
        from minio import Minio
    except ImportError:
        raise StorageError("python package 'minio' is not installed (pip install minio)")
    return Minio(ep, access_key=os.environ.get("MINIO_ACCESS_KEY", ""), secret_key=os.environ.get("MINIO_SECRET_KEY", ""),
                 secure=os.environ.get("MINIO_SECURE", "0") == "1")


def _bucket():
    return os.environ.get("MINIO_BUCKET", "healthcare-records")


def minio_health():
    if not os.environ.get("MINIO_ENDPOINT"):
        return {"configured": False, "healthy": False, "endpoint": None, "message": "MinIO not configured; IPFS is the active storage"}
    try:
        c = _minio_client()
        ok = c.bucket_exists(_bucket())
        return {"configured": True, "healthy": True, "endpoint": os.environ["MINIO_ENDPOINT"], "bucket": _bucket(), "bucket_exists": bool(ok)}
    except Exception as exc:
        return {"configured": True, "healthy": False, "endpoint": os.environ.get("MINIO_ENDPOINT"), "error": str(exc)[:160]}


def choose(requested=None):
    want = (requested or os.environ.get("STORAGE_BACKEND", "auto")).lower()
    if want in ("ipfs", "minio"):
        return want
    if ipfs_health()["healthy"]:
        return "ipfs"
    if minio_health().get("healthy"):
        return "minio"
    raise StorageError("no storage backend is reachable (start IPFS: ipfs daemon, or configure MinIO)")


def put(data: bytes, name="record.bin", backend=None):
    """Store bytes, return (pointer, backend). Pointer is a CID (ipfs) or minio://bucket/object."""
    if len(data) > MAX_BYTES:
        raise StorageError("file larger than 5 MB")
    b = choose(backend)
    if b == "ipfs":
        try:
            r = requests.post(ipfs_api() + "/api/v0/add", params={"pin": "true", "cid-version": "0"},
                              files={"file": (name, data)}, timeout=TIMEOUT)
            r.raise_for_status()
            return r.json()["Hash"], "ipfs"
        except Exception as exc:
            raise StorageError(f"IPFS add failed: {str(exc)[:120]}")
    try:
        c = _minio_client()
        if c is None:
            raise StorageError("MinIO is not configured (set MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY)")
        if not c.bucket_exists(_bucket()):
            c.make_bucket(_bucket())
        obj = hashlib.sha256(data).hexdigest()
        c.put_object(_bucket(), obj, io.BytesIO(data), len(data))
        return f"minio://{_bucket()}/{obj}", "minio"
    except StorageError:
        raise
    except Exception as exc:
        raise StorageError(f"MinIO put failed: {str(exc)[:120]}")


def get(pointer: str) -> bytes:
    try:
        if pointer.startswith("minio://"):
            bucket, _, obj = pointer[len("minio://"):].partition("/")
            c = _minio_client()
            if c is None:
                raise StorageError("MinIO is not configured")
            r = c.get_object(bucket, obj)
            try:
                return r.read()
            finally:
                r.close()
                r.release_conn()
        r = requests.post(ipfs_api() + "/api/v0/cat", params={"arg": pointer}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.content
    except StorageError:
        raise
    except Exception as exc:
        raise StorageError(f"retrieval failed: {str(exc)[:120]}")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def status():
    ip, mi = ipfs_health(), minio_health()
    active = None
    try:
        active = choose()
    except StorageError:
        pass
    return {"active_backend": active, "ipfs": ip, "minio": mi}
