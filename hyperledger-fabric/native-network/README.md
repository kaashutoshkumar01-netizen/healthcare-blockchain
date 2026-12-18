# Native Fabric test network (no Docker)

Runs a REAL Hyperledger Fabric 2.5 network on one machine from the official release binaries:
1 Raft orderer, 1 peer (HospitalA), a second member organisation (HospitalB, no peer), channel `healthchannel`,
and the chaincode in `../chaincode/healthcare` as an external service (chaincode-as-a-service).
Patient identities are X.509 certificates carrying the attribute `patient.id`, signed by the HospitalA CA.

Needs: bash, openssl, curl, Node 18+, npm. Internet access to github.com and the npm registry.

    ./run_all.sh          # download binaries, build crypto, start network, deploy chaincode, run the checks
    ./stop.sh             # stop everything

Files: `01_setup.sh` (download, crypto, genesis block), `02_start.sh` (orderer, peer, channel),
`03_deploy.sh` (package, install, approve, commit, start chaincode), `04_test.sh` (the checks), `identities.sh` (attribute certificates).
Everything is written to `./work` (safe to delete).

This is a single-peer, single-orderer test network on localhost with TLS. It proves the chaincode
runs on real Fabric (endorsement, ordering, commit, identity checks). It is NOT a multi-organisation production deployment.

## API to Fabric
`./05_api_test.sh` starts the FastAPI backend with `FABRIC_MIRROR=1` (settings from `./backend_env.sh`), runs register, consent, access and revoke over HTTP,
and then reads the events back from the Fabric ledger with `GetEvents`. Only ids and event types are sent. See `TEST_OUTPUT.txt` for a saved run.

Troubleshooting: `peer chaincode invoke` needs `--waitForEvent` or reads can run before the block commits; the peer needs TLS because it uses the same setting to talk to the TLS orderer;
the attribute certificates must not carry an extended-key-usage restriction.
