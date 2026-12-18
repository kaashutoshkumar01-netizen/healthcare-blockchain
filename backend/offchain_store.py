"""
offchain_store.py
-------------------
Simulates off-chain storage (e.g. IPFS) for large multimodal payloads —
medical imaging, genomic files, wearable-device logs — that are far too
large to put directly on a blockchain.

Only a content hash ("CID") ever goes on-chain. The actual file lives
here, and anyone holding the CID can fetch it and verify it hasn't been
altered by re-hashing and comparing.
"""

import hashlib


class OffChainStore:
    def __init__(self):
        self._data = {}  # cid -> raw bytes/content

    @staticmethod
    def _cid(content: str) -> str:
        return "cid_" + hashlib.sha256(content.encode()).hexdigest()[:16]

    def store(self, content: str) -> str:
        """Store multimodal content, return its content-addressed ID."""
        cid = self._cid(content)
        self._data[cid] = content
        return cid

    def retrieve(self, cid: str) -> str:
        if cid not in self._data:
            raise KeyError(f"No off-chain object found for {cid}")
        return self._data[cid]

    def verify(self, cid: str) -> bool:
        """Re-hash current stored content and confirm it still matches its CID —
        this is the multimodal-data equivalent of the blockchain's tamper check."""
        if cid not in self._data:
            return False
        return self._cid(self._data[cid]) == cid

    def tamper(self, cid: str, new_content: str):
        """Simulates someone altering the off-chain file directly (e.g. a
        compromised storage node) without updating the on-chain hash."""
        if cid in self._data:
            self._data[cid] = new_content
