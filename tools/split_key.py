"""Split a secret (for example LEDGER_SIGNING_KEY) into N shares so that any K of them rebuild it, and fewer than K reveal nothing
(Shamir secret sharing; the idea of book chapter 4, section 4.3).

  python tools/split_key.py split  --k 2 --n 3        reads the secret from stdin, prints N shares
  python tools/split_key.py combine SHARE SHARE ...   prints the secret

Give each share to a different person or place (admin, supervisor, offline safe). One lost share is survivable; one stolen share is useless.
Pure Python, no dependency. Shares look like  1-<hex>  (index-value).
"""
import secrets, sys

P = 2 ** 521 - 1                          # a prime larger than any secret up to 64 bytes


def split(secret: bytes, k: int, n: int):
    if not (2 <= k <= n <= 255) or len(secret) > 64:
        raise ValueError("need 2 <= k <= n <= 255 and a secret of at most 64 bytes")
    s = int.from_bytes(b"\x01" + secret, "big")                    # leading 1 keeps leading zero bytes
    coef = [s] + [secrets.randbelow(P) for _ in range(k - 1)]
    out = []
    for x in range(1, n + 1):
        y = 0
        for c in reversed(coef):
            y = (y * x + c) % P
        out.append(f"{x}-{y:x}")
    return out


def combine(shares):
    pts = []
    for sh in shares:
        x, y = sh.strip().split("-"); pts.append((int(x), int(y, 16)))
    if len({x for x, _ in pts}) != len(pts):
        raise ValueError("duplicate shares")
    s = 0
    for i, (xi, yi) in enumerate(pts):
        num = den = 1
        for j, (xj, _) in enumerate(pts):
            if i != j:
                num = num * (-xj) % P; den = den * (xi - xj) % P
        s = (s + yi * num * pow(den, -1, P)) % P
    raw = s.to_bytes((s.bit_length() + 7) // 8, "big")
    if not raw or raw[0] != 1:
        raise ValueError("these shares do not rebuild a secret (too few, or from different splits)")
    return raw[1:]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "split":
        k = int(sys.argv[sys.argv.index("--k") + 1]) if "--k" in sys.argv else 2; n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 3
        print("\n".join(split(sys.stdin.read().strip().encode(), k, n)))
    elif len(sys.argv) > 2 and sys.argv[1] == "combine":
        print(combine(sys.argv[2:]).decode())
    else:
        sys.exit(__doc__)
