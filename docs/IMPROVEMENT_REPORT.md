# Improvement report (teacher feedback)

| # | Point | Done and tested | Partly done | Pending |
|---|---|---|---|---|
| 1 | Real blockchain proof | Fabric invokes were already real; tx ID now returned; `/admin/fabric/tx/{id}` block proof; EVM anchor + on-chain Merkle verify on a real local node | Fabric proof untested on a live network; Sepolia run needs a wallet | Run on your Fabric network and on Sepolia, keep the output |
| 2 | UI/UX | Fabric dashboard moved onto the app's tokens (type scale, spacing, accent, dark theme); fixed 404 CSS/JS paths and overlapping action bar; primary navigation reduced to 4 links; Verify page added | Teacher's in-class guidance not received; applied general rules instead (one type scale, one accent, 4 nav links, no overflow at 360/768/1366 px on 16 pages) | Hotfix JS files (`healthcare-*-fix.js`) are still separate |
| 3 | Reliability | Idempotency keys, one safe retry on network drop, durable outbox with backoff (status in `/ledger/status`), revoke = signed event referencing the grant | | Failed-delivery detail view in the dashboard |
| 4 | Security | Replay (nonce + timestamp), per-user write rate limit, stricter validation, public/admin route audit test | `REPLAY_STRICT` is opt-in; rate limit is per process | Turn strict mode on for production |
| 5 | Engineering | Three hotfix CSS files merged into `css/healthcare-app.css` (screenshot identical); appointments moved to `backend/domain/` with its own test; README, docs index, architecture, feature status; markdown moved from root to `docs/`; new code in separate modules with tests | Only appointments moved to the domain layer | Same pattern for consent, documents, emergency |
| 6 | Overengineering | Feature status matrix; nothing removed. Multi-node ON by default (tested on a real 3-node cluster; found and fixed a gas limit that my contract change had broken); MinIO ON in docker compose | MinIO tested with a stand-in client only; compose not started | Your decision on cutting travel/research/charts |
| 7 | Testing | 66 tests pass, 1 fails only because it needs public DNS; 8 Hardhat tests pass | Hospital A to B flow needs live Fabric | Run `e2e/` against the live network |
