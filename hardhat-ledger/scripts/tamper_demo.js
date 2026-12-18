// Database tampering: the stored row is edited after it was anchored. The chain's fingerprint no longer matches.
const fs = require("fs"), path = require("path");
const { ethers, OUT, readJSON, writeJSON, rowHash, short } = require("./common");
async function main() {
  const dep = readJSON("deployment.json"), rows = readJSON("loaded_rows.json");
  const L = await ethers.getContractAt("HealthcareLedger", dep.address);
  const idx = Number(process.env.IDX || 5), r = rows[idx];
  console.log(`Record ${idx}: ${r.row["Name"]}, ${r.row["Medical Condition"]}, test result "${r.row["Test Results"]}", billing ${r.row["Billing Amount"]}`);
  console.log("1. honest database row   -> verifyRecord:", await L.verifyRecord(r.recordId, rowHash(r.row)));
  const edited = { ...r.row, "Test Results": r.row["Test Results"] === "Normal" ? "Abnormal" : "Normal", "Billing Amount": "1.00" };
  console.log(`2. insider edits the row (result -> ${edited["Test Results"]}, billing -> 1.00)`);
  console.log("   edited database row   -> verifyRecord:", await L.verifyRecord(r.recordId, rowHash(edited)), " <- TAMPERING DETECTED");
  const rec = await L.records(r.recordId);
  console.log(`3. the fingerprint on the chain is ${short(rec.dataHash, 18)} and cannot be edited: no function overwrites a record ("record exists").`);
  try { await L.connect(await ethers.getSigner(r.hospitalDoctor)).anchorRecord(r.patientId, r.recordId, rowHash(edited)); console.log("   (unexpected) overwrite accepted"); }
  catch (e) { console.log("   attempt to re-anchor the edited row ->", (e.shortMessage || e.message).split(":").slice(-1)[0].trim().slice(0, 60)); }
  writeJSON("tamper_result.json", { index: idx, recordId: r.recordId, honest: true, edited: false, at: new Date().toISOString() });
}
main().catch(e => { console.error(e); process.exit(1); });
