"""Backup and restore check for the two SQLite databases (app data + ledger).

  python tools/backup.py backup  [--out DIR] [--keep 14] [--encrypt]
  python tools/backup.py verify  BACKUP_DIR_OR_FILE [--decrypt]
  python tools/backup.py keygen            (prints a new BACKUP_KEY for --encrypt)

Reads DATABASE_URL (sqlite:///path) and LEDGER_DB like the app. Uses SQLite's own online backup, so it is safe while the
app is running. With --encrypt each file is encrypted with Fernet using the BACKUP_KEY environment variable
(health data must not sit unencrypted on a backup disk). The ledger signing key file is NOT copied: keep it in your
secret store (see docs/BACKUP_AND_KEYS.md); a backup that holds both the data and the key defeats the point of the key.
Verify: opens each copy, runs PRAGMA integrity_check, and for the ledger re-checks every hash link.
"""
import argparse, glob, hashlib, json, os, shutil, sqlite3, sys, tempfile, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))


def _paths():
    url = os.environ.get("DATABASE_URL", "sqlite:///./healthcare.db")
    if not url.startswith("sqlite:///"):
        sys.exit("Only sqlite databases are supported by this tool.")
    return {"app": url[len("sqlite:///"):], "ledger": os.environ.get("LEDGER_DB", "ledger.db")}


def _fernet():
    from cryptography.fernet import Fernet
    k = os.environ.get("BACKUP_KEY")
    if not k:
        sys.exit("Set BACKUP_KEY (python tools/backup.py keygen).")
    return Fernet(k.encode())


def _copy(src, dst):
    with sqlite3.connect(f"file:{src}?mode=ro", uri=True) as a, sqlite3.connect(dst) as b:
        a.backup(b)
    b.close()


def backup(out, keep, encrypt):
    stamp = time.strftime("%Y%m%d-%H%M%S"); d = os.path.join(out, stamp); os.makedirs(d, exist_ok=True)
    manifest = {"created": stamp, "files": {}}
    for name, src in _paths().items():
        if not os.path.exists(src):
            print(f"skip {name}: {src} not found"); continue
        dst = os.path.join(d, f"{name}.db"); _copy(src, dst)
        if encrypt:
            data = open(dst, "rb").read(); open(dst + ".enc", "wb").write(_fernet().encrypt(data)); os.remove(dst); dst += ".enc"
        manifest["files"][os.path.basename(dst)] = hashlib.sha256(open(dst, "rb").read()).hexdigest()
    json.dump(manifest, open(os.path.join(d, "manifest.json"), "w"), indent=2)
    for old in sorted(glob.glob(os.path.join(out, "[0-9]" * 8 + "-*")))[:-keep]:
        shutil.rmtree(old)
    print("backup written:", d); return d


def _check_db(path, name):
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as c:
        r = c.execute("PRAGMA integrity_check").fetchone()[0]
        if r != "ok":
            return False, f"{name}: integrity_check says {r}"
        if name == "ledger":
            from blockchain import HealthcareBlockchain
            try:
                led = HealthcareBlockchain(difficulty=2, db_path=path)
            except ValueError as e:                                  # the loader itself refuses a broken chain
                return False, f"ledger chain invalid: {e}"
            ok, msg = led.is_chain_valid()
            if not ok:
                return False, f"ledger chain invalid: {msg}"
            return True, f"ledger ok: {len(led.chain)} blocks, chain valid"
        n = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        return True, f"{name} ok: {n} tables"


def verify(target, decrypt):
    d = target if os.path.isdir(target) else os.path.dirname(target)
    mf = os.path.join(d, "manifest.json"); good = True
    if os.path.exists(mf):
        for f, h in json.load(open(mf))["files"].items():
            ok = os.path.exists(os.path.join(d, f)) and hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest() == h
            print(("ok   " if ok else "FAIL ") + f"checksum {f}"); good &= ok
    for name in ("app", "ledger"):
        p = os.path.join(d, f"{name}.db"); tmp = None
        if not os.path.exists(p) and os.path.exists(p + ".enc"):
            if not decrypt:
                print(f"skip {name}: encrypted (use --decrypt with BACKUP_KEY)"); continue
            tmp = tempfile.mkdtemp(); p2 = os.path.join(tmp, f"{name}.db"); open(p2, "wb").write(_fernet().decrypt(open(p + ".enc", "rb").read())); p = p2
        if not os.path.exists(p):
            print(f"skip {name}: not in this backup"); continue
        ok, msg = _check_db(p, name); print(("ok   " if ok else "FAIL ") + msg); good &= ok
        if tmp: shutil.rmtree(tmp)
    return good


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["backup", "verify", "keygen"]); ap.add_argument("target", nargs="?")
    ap.add_argument("--out", default="backups"); ap.add_argument("--keep", type=int, default=14); ap.add_argument("--encrypt", action="store_true"); ap.add_argument("--decrypt", action="store_true")
    a = ap.parse_args()
    if a.cmd == "keygen":
        from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())
    elif a.cmd == "backup":
        d = backup(a.out, a.keep, a.encrypt); sys.exit(0 if verify(d, a.encrypt) else 1)
    else:
        if not a.target: sys.exit("give the backup folder")
        sys.exit(0 if verify(a.target, a.decrypt) else 1)
