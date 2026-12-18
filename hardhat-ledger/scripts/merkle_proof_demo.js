// Merkle proof: prove ONE dataset row belongs to the batch anchored on-chain, using only log2(n) hashes. The CONTRACT does the check.
const { ethers, readJSON, short, merkle, proofOf } = require("./common");
async function main() {
  const dep = readJSON("deployment.json"), rows = readJSON("loaded_rows.json");
  const L = await ethers.getContractAt("HealthcareLedger", dep.address);
  const nb = Number(await L.batchCount()); const batch = await L.batches(nb - 1);
  const leaves = rows.map(r => r.hash); const m = merkle(leaves);
  console.log(`Batch #${nb - 1} anchored on-chain: root ${short(batch.root, 18)} for ${batch.count} records`);
  console.log(`Root recomputed from the database rows: ${short(m.root, 18)}  ${m.root === batch.root ? "MATCH" : "MISMATCH"}`);
  const idx = Number(process.env.IDX || 3), proof = proofOf(m.levels, idx);
  console.log(`\nRecord #${idx} (${rows[idx].row["Medical Condition"]}, ${rows[idx].row["Hospital"]})  leaf ${short(leaves[idx], 14)}`);
  console.log(`Proof = ${proof.length} sibling hashes:`); proof.forEach((h, i) => console.log(`  ${i + 1}. ${short(h, 18)}`));
  console.log("Contract.verifyProof(proof, root, leaf) ->", await L.verifyProof(proof, batch.root, leaves[idx]));
  const forged = { ...rows[idx].row, "Test Results": rows[idx].row["Test Results"] === "Normal" ? "Abnormal" : "Normal" };
  const { rowHash } = require("./common");
  console.log(`\nSomeone edits this row in the database (Test Results -> ${forged["Test Results"]}):`);
  console.log("Contract.verifyProof(proof, root, hash(edited row)) ->", await L.verifyProof(proof, batch.root, rowHash(forged)));
}
main().catch(e => { console.error(e); process.exit(1); });
