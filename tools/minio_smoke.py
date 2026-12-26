"""Check a REAL MinIO server end to end: store a file, read it back, compare SHA-256.
   MINIO_ENDPOINT=localhost:9000 MINIO_ACCESS_KEY=... MINIO_SECRET_KEY=... python tools/minio_smoke.py"""
import hashlib, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import storage_backends as sb

data = os.urandom(4096)
os.environ["STORAGE_BACKEND"] = "minio"
print("health:", sb.minio_health())
pointer, backend = sb.put(data, "smoke.bin")
back = sb.get(pointer)
ok = back == data and hashlib.sha256(back).hexdigest() == sb.sha256_hex(data)
print(pointer, backend, "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
