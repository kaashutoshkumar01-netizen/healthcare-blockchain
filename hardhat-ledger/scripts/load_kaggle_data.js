// Loads real rows of the Kaggle "Healthcare Dataset" (prasad22) onto the chain as consent / record / access transactions.
//   N=40 npx hardhat run scripts/load_kaggle_data.js --network localhost
// Only fingerprints go on-chain. The rows themselves stay in out/loaded_rows.json (this plays the part of the hospital database).
const { ethers, loadKaggle, rowHash, pid, rid, short, readJSON, writeJSON, merkle } = require("./common");
async function main() {
  const dep = readJSON("deployment.json"); if (!dep) throw new Error("Run npm run deploy first");
  const [owner, docA, docB, lab, insurer] = await ethers.getSigners();
  const L = await ethers.getContractAt("HealthcareLedger", dep.address);
  const N = Number(process.env.N || 40);
  const rows = loadKaggle(N);
  const funder = owner; const loaded = [], leaves = [];
  const now = (await ethers.provider.getBlock("latest")).timestamp, day = 86400;
  console.log(`Loading ${rows.length} real dataset rows (each patient has their own wallet)...`);
  for (let i = 0; i < rows.length; i++) {
    const row = rows[i];
    const wallet = ethers.Wallet.createRandom().connect(ethers.provider);          // the patient's own key
    await ethers.provider.send("hardhat_setBalance", [wallet.address, "0x56BC75E2D63100000"]);
    const doctor = i % 2 === 0 ? docA : docB;                                     // Hospital A / Hospital B alternate
    await (await L.connect(wallet).registerPatient(pid(i))).wait();
    await (await L.connect(wallet).grantConsent(pid(i), doctor.address, now + 30 * day)).wait();   // 1. consent
    const h = rowHash(row);
    await (await L.connect(doctor).anchorRecord(pid(i), rid(i), h)).wait();       // 2. record fingerprint
    await (await L.connect(doctor).requestAccess(pid(i), rid(i))).wait();         // 3. access, allowed
    if (i % 4 === 1) await (await L.connect(doc_other(i)).requestAccess(pid(i), rid(i))).wait();   // 4. the other hospital, NO consent -> refused, logged
    if (row["Admission Type"] === "Emergency") await (await L.connect(docA).emergencyAccess(pid(i), "Emergency admission, patient unable to consent")).wait();   // 5. dataset says Emergency
    loaded.push({ index: i, patientId: pid(i), recordId: rid(i), hash: h, hospitalDoctor: doctor.address, row });
    leaves.push(h);
    if ((i + 1) % 10 === 0) console.log(`  ${i + 1}/${rows.length} patients done`);
  }
  function doc_other(i) { return i % 2 === 0 ? docB : docA; }
  const m = merkle(leaves);
  await (await L.connect(docA).anchorBatch(m.root, leaves.length)).wait();         // 6. one Merkle root for all records
  writeJSON("loaded_rows.json", loaded);
  console.log("Anchored batch Merkle root", short(m.root, 18), "for", leaves.length, "records");
  console.log("Latest block:", await ethers.provider.getBlockNumber());
}
main().catch(e => { console.error(e); process.exit(1); });
