# What only a live network can prove (run these on your machine)

The sandbox this project was improved in has no Fabric network, no Docker and no public internet, so these four checks are yours to run. Each has a pass condition.

1. **Fabric transaction proof.** Start the 2-org network (`hyperledger-fabric/native-network-2org`), start the backend with `FABRIC_MIRROR=1`, log in as admin, grant a consent as a patient. Dashboard → Transactions → Load events → **Prove** on the newest row.
   Pass: validation `VALID`, hash chain check `PASSED`, and the block number equals `peer channel getinfo` height − 1 (or an earlier block).
2. **Hospital A → Hospital B.** Dashboard → Cross-hospital access, request access without consent (must be refused), grant consent, request again (must succeed and return a transaction ID), then Prove it.
3. **Sepolia.** `docs/ONCHAIN_ANCHORING.md`: new throw-away wallet, faucet ETH, `SEPOLIA_RPC_URL` and `PRIVATE_KEY` in your shell only, run `npx hardhat run scripts/anchor_ledger.js --network sepolia`. Pass: the printed tx hash opens on https://sepolia.etherscan.io and `/ledger/onchain/verify/{index}` says accepted.
4. **docker compose.** `docker compose up --build` (see header of `docker-compose.yml` for the three secrets), then `MINIO_ENDPOINT=localhost:9000 ... python tools/minio_smoke.py` (publish port 9000 for the check) and open Dashboard → Hardhat nodes: agreement `MATCHED`.
