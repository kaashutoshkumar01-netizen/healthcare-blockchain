"""Diffie-Hellman (X25519) key wrapping so Hospital A can give Hospital B the key to ONE encrypted document without ever
sending the key itself.

  1. Hospital A encrypts the file with a random 256-bit document key (AES-256-GCM) and stores only the ciphertext off-chain.
  2. For each hospital allowed to read it, A makes a fresh (ephemeral) X25519 key pair, does ECDH with that hospital's PUBLIC
     key, derives a wrapping key with HKDF-SHA256 and AES-GCM-encrypts the document key with it.
  3. Only the holder of that hospital's PRIVATE key can repeat the ECDH and unwrap the document key.

Hospital key pairs are derived from HEALTHCARE_SECRET_KEY + the hospital name (demo convenience, so both hospitals work in a
single process). In a real two-machine setup each hospital generates its own private key and only publishes the public key.
"""
import base64
import hashlib
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def _b64(b):
    return base64.b64encode(b).decode()


def _unb64(s):
    return base64.b64decode(s)


def _private(hospital):
    seed = hashlib.sha256(b"hospital-x25519|" + os.environ.get("HEALTHCARE_SECRET_KEY", "").encode() + b"|" + hospital.encode()).digest()
    return X25519PrivateKey.from_private_bytes(seed)


def public_key(hospital) -> str:
    return _b64(_private(hospital).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def encrypt_document(plaintext: bytes):
    key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    return key, nonce + AESGCM(key).encrypt(nonce, plaintext, None)


def decrypt_document(key: bytes, blob: bytes) -> bytes:
    return AESGCM(key).decrypt(blob[:12], blob[12:], None)


def _wrap_key(shared: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"healthcare-doc-key-wrap").derive(shared)


def wrap_for(hospital, doc_key: bytes) -> dict:
    eph = X25519PrivateKey.generate()
    peer = X25519PublicKey.from_public_bytes(_unb64(public_key(hospital)))
    wk = _wrap_key(eph.exchange(peer))
    nonce = os.urandom(12)
    return {"for": hospital, "ephemeral_public": _b64(eph.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)),
            "nonce": _b64(nonce), "wrapped_key": _b64(AESGCM(wk).encrypt(nonce, doc_key, None))}


def unwrap(hospital, wrapped: dict) -> bytes:
    eph = X25519PublicKey.from_public_bytes(_unb64(wrapped["ephemeral_public"]))
    wk = _wrap_key(_private(hospital).exchange(eph))
    return AESGCM(wk).decrypt(_unb64(wrapped["nonce"]), _unb64(wrapped["wrapped_key"]), None)
