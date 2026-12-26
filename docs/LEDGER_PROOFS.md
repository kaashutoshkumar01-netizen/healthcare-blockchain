# Ledger proofs: Merkle root, signed blocks, signed anchors

Added from the book *Bitcoin and Cryptocurrency Technologies* (Narayanan et al., 2016): section 1.2 (hash pointers, Merkle trees, proof of membership; keep the head hash where the attacker cannot change it), 1.3 and 1.4 (signatures, public keys as identities) and chapter 4 (key handling). Code: `backend/ledger_proof.py`, wiring in `ledger_bridge.py`, `main.py`, `routers/admin.py`. Block hashes are unchanged, so old ledgers keep working.

## 1. Merkle root and proof of membership
- A binary tree over all block hashes. Leaf = SHA-256(0x00 + block hash); inner node = SHA-256(0x01 + left + right). The different prefixes stop a leaf being passed off as an inner node. An odd node moves up unchanged.
- `GET /ledger/merkle` -> root and block count. `GET /ledger/proof/{n}` -> block hash, root, and the sibling hashes (about log2(n) steps). `POST /ledger/verify-proof` checks one.
- In the app: Ledger status -> "Check one block". The browser re-computes the proof itself with WebCrypto, so you do not have to trust the server's answer.
- Public data only: block hashes, no patient data.

## 2. Signed blocks
- Ed25519 signature over `healthcare-ledger-block|index|hash` for every new block, in table `block_signatures` (the block data itself is unchanged).
- The key comes from `LEDGER_SIGNING_KEY` (base64 of 32 bytes) or, if not set, a key file `ledger_signing.key` next to the ledger database (mode 600). `GET /ledger/public-key` publishes the public half.
- Blocks made before this feature stay "unsigned"; they are never signed after the fact, because that would claim more than is true. The status panel shows signed / unsigned / bad counts.

## 3. Signed anchors (outside copy of the chain head)
- An anchor = height, head hash, Merkle root, time, signature. `GET /ledger/anchor` (anyone) or `POST /admin/ledger/anchor` (admin; stored, and sent to the Fabric mirror if it is on). The panel has "Download anchor" and "Verify an anchor file".
- Keep a copy where the server cannot change it (email, print-out). If someone rebuilds the whole chain with every hash valid, the old anchor fails: wrong block at that height, different Merkle root, or a shorter chain. The test builds exactly that attack.

## Tested
`backend/test_ledger_proofs.py` (Merkle for sizes 1 to 33 and every index, tampered path/side/hash, domain separation, signatures, damaged signature, key file mode 600, endpoints and role guards, forged anchor, chain rebuild attack) and `e2e/ui_ledger_proofs.py` (browser proof check, anchor download/verify/forged/non-file, phone width).

## Honest limits
- One server key signs everything: it proves "this server wrote it", not which hospital or user. Per-hospital keys would need a real multi-hospital setup.
- Whoever holds the signing key can sign a rewritten chain. Keep the key off the database host or in a secret store, back it up, and keep anchors elsewhere. A real deployment would use a hardware or cloud key service.
- An anchor protects only up to the moment it was made; events after it are protected once the next anchor is saved. Make anchors regularly (for example daily).
- Merkle proofs show inclusion of a block hash; they do not show that the event inside is true.
- Hindi covers the static labels; the result sentences of the proof panel are English only.

## Patient-facing use
In the patient view, each row of "Who accessed my data" has a **Verify** button. It fetches the Merkle proof for that ledger block and checks it in the browser, so the patient can confirm the entry really is in the ledger. It proves the entry exists in the ledger, not that the underlying action was justified.
