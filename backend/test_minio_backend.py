"""MinIO storage path with an in-memory stand-in for the MinIO client (the real-server check is tools/minio_smoke.py)."""
import io
import pytest
import storage_backends as sb


class FakeMinio:
    def __init__(self): self.buckets = {}
    def bucket_exists(self, b): return b in self.buckets
    def make_bucket(self, b): self.buckets[b] = {}
    def put_object(self, b, o, data, n): self.buckets[b][o] = data.read()
    def get_object(self, b, o):
        body = self.buckets[b][o]
        class R:
            def read(s): return body
            def close(s): pass
            def release_conn(s): pass
        return R()


def test_minio_roundtrip_and_hash(monkeypatch):
    fake = FakeMinio()
    monkeypatch.setattr(sb, "_minio_client", lambda: fake)
    monkeypatch.setenv("STORAGE_BACKEND", "minio")
    data = b"lab report 123"
    pointer, backend = sb.put(data, "r.txt")
    assert backend == "minio" and pointer.startswith("minio://") and pointer.endswith(sb.sha256_hex(data))
    assert sb.get(pointer) == data                       # object name is the SHA-256: content-addressed like IPFS


def test_minio_not_configured_and_size_limit(monkeypatch):
    monkeypatch.setattr(sb, "_minio_client", lambda: None)
    monkeypatch.setenv("STORAGE_BACKEND", "minio")
    with pytest.raises(sb.StorageError):
        sb.put(b"x")
    with pytest.raises(sb.StorageError):
        sb.put(b"x" * (sb.MAX_BYTES + 1))


def test_auto_falls_back_to_minio_when_ipfs_is_down(monkeypatch):
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    monkeypatch.setattr(sb, "ipfs_health", lambda: {"healthy": False})
    monkeypatch.setattr(sb, "minio_health", lambda: {"healthy": True})
    assert sb.choose() == "minio"
