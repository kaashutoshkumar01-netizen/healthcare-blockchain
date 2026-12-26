# Runtime recovery files

- Hardhat replay snapshots are preserved under runtime/hardhat-ledger/.
- systemd unit templates and drop-ins are copied under systemd/.
- Fabric configuration files are copied under fabric/.
- Private keys, MSP signing identities, wallets, environment secrets,
  and live ledger databases are not included in this public bundle.
- Restore snapshots only after backing up the current runtime state.
- Recreate Fabric identities and network state using the project's
  deployment scripts; do not copy public demo configuration over a live network.
