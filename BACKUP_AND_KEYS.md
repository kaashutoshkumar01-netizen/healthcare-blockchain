# Backups, health check and key handling

## Health check
`GET /healthz` answers `{"status":"ok"}` when the database and ledger can be read, otherwise 503 with no details. The Dockerfile now has a `HEALTHCHECK` that calls it, and `tools/` is copied into the image so the backup tool runs inside the container too.

## Backups (`tools/backup.py`)
```
python tools/backup.py keygen                               # once: prints a BACKUP_KEY
BACKUP_KEY=... python tools/backup.py backup --encrypt --out /backups --keep 14
BACKUP_KEY=... python tools/backup.py verify /backups/20261104-020000 --decrypt
```
- Uses SQLite's online backup: safe while the app runs. Copies the app database and the ledger database.
- `--encrypt` encrypts every file (Fernet). Health data should not sit unencrypted on a backup disk.
- Every backup is verified straight away: file checksums, `PRAGMA integrity_check`, and a full re-check of every ledger hash link. A damaged or edited ledger copy is reported as FAIL.
- The ledger signing key is deliberately NOT in the backup (see below).
- Run it daily from cron or a scheduler, and practise a restore: copy the files back to `DATABASE_URL` / `LEDGER_DB` paths and start the app.

## Keys
| Secret | What it protects | Keep it |
|---|---|---|
| `HEALTHCARE_SECRET_KEY` | login tokens, reset codes | in the secret store / environment, never in the repository |
| `LEDGER_SIGNING_KEY` (or `ledger_signing.key` next to the ledger database) | block and anchor signatures | separate from the data backups; back it up on its own |
| `BACKUP_KEY` | decrypting backups | with the person who restores, not on the same disk as the backups |

Splitting a key (book chapter 4, section 4.3, secret sharing): 
```
echo "<base64 signing key>" | python tools/split_key.py split --k 2 --n 3     # prints 3 shares
python tools/split_key.py combine 1-... 3-...                                  # any 2 rebuild it
```
Give the shares to different people or places (admin, supervisor, offline safe). One lost share is survivable; one stolen share reveals nothing. The tool is pure Python and is tested for every pair and triple, repeated shares and leading zero bytes.

## Honest limits
- SQLite only. A production hospital system would use a managed database with its own backup and point-in-time recovery.
- The backup tool does not copy to another machine; use your own off-site copy (object storage, another server).
- A restore was tested as a verify step, not by running the whole app against restored files on a second machine.
- Login and reset throttling: in memory by default. Set `RATELIMIT_DB=/path/ratelimit.db` (the Docker image does) and the counters live in SQLite, so a restart does not unlock an attacker and several workers on ONE machine share limits. Several machines would still need Redis or a shared database.
