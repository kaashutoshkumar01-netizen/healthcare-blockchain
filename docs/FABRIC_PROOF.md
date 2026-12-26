# Proving a real Fabric transaction

1. Submit an invoke (dashboard → Cross-hospital access, or `peer chaincode invoke`). The response now includes `transaction_id`.
2. Dashboard → Transactions → **Prove a transaction on the ledger** (or the Prove button in the events table), or call `GET /admin/fabric/tx/{txid}` as admin.
3. The backend asks the peer's system chaincode `qscc` (`GetBlockByTxID`), decodes the block with `configtxlator` (must sit next to the `peer` binary), and returns:
   block number, position in the block, validation code (`VALID`, `MVCC_READ_CONFLICT`, ...), the block header hash **recomputed locally**
   (SHA-256 of the ASN.1 header exactly as Fabric builds it), and whether that hash equals the next block's `previous_hash` (or the channel head hash).
4. `GET /admin/fabric/chain` returns channel height and head hash (`peer channel getinfo`).

Check by hand: `peer channel getinfo -c healthchannel` and compare `currentBlockHash` (base64) with `block_header_hash` (hex) of the last block.

If the peer or `configtxlator` is missing the endpoint answers 503; it never returns invented data. The header-hash function is tested against reference values from Go's `encoding/asn1`; the end-to-end path is tested with a faked peer only.
