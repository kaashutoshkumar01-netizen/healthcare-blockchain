const fs = require("fs"), path = require("path");
const { ethers } = require("hardhat");
const OUT = path.join(__dirname, "..", "out");
const DATA = path.join(__dirname, "..", "data");
fs.mkdirSync(OUT, { recursive: true });

function parseCSV(text) {                       // small CSV reader (handles quotes)
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { f += '"'; i++; } else if (c === '"') q = false; else f += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(f); f = ""; }
    else if (c === "\n") { row.push(f.replace(/\r$/, "")); rows.push(row); row = []; f = ""; }
    else f += c;
  }
  if (f || row.length) { row.push(f); rows.push(row); }
  const head = rows.shift();
  return rows.filter(r => r.length === head.length).map(r => Object.fromEntries(head.map((h, i) => [h, r[i]])));
}
const loadKaggle = (n) => parseCSV(fs.readFileSync(path.join(DATA, "kaggle_healthcare_sample_2000.csv"), "utf8")).slice(0, n);
// the fingerprint of a record: keccak256 of its canonical JSON (keys sorted). This is what goes on the chain, never the data.
const canon = (row) => JSON.stringify(Object.fromEntries(Object.keys(row).sort().map(k => [k, row[k]])));
const rowHash = (row) => ethers.keccak256(ethers.toUtf8Bytes(canon(row)));
const pid = (i) => ethers.id("PATIENT:KAGGLE-" + String(i + 1).padStart(6, "0"));
const rid = (i) => ethers.id("RECORD:KAGGLE-" + String(i + 1).padStart(6, "0"));
const short = (h, n = 10) => h ? h.slice(0, n) + "…" : "";
const readJSON = (f, d) => { try { return JSON.parse(fs.readFileSync(path.join(OUT, f), "utf8")); } catch { return d; } };
const writeJSON = (f, v) => fs.writeFileSync(path.join(OUT, f), JSON.stringify(v, null, 2));

// Merkle tree with sorted pairs: matches HealthcareLedger.verifyProof
const hp = (a, b) => (a.toLowerCase() < b.toLowerCase() ? ethers.keccak256(ethers.concat([a, b])) : ethers.keccak256(ethers.concat([b, a])));
function merkle(leaves) {
  let lv = leaves.slice(); const levels = [lv];
  while (lv.length > 1) { const nx = []; for (let i = 0; i < lv.length; i += 2) nx.push(i + 1 < lv.length ? hp(lv[i], lv[i + 1]) : lv[i]); lv = nx; levels.push(lv); }
  return { root: lv[0], levels };
}
function proofOf(levels, idx) {
  const p = []; let i = idx;
  for (const lv of levels.slice(0, -1)) { const s = i ^ 1; if (s < lv.length) p.push(lv[s]); i >>= 1; }
  return p;
}
module.exports = { ethers, OUT, loadKaggle, canon, rowHash, pid, rid, short, readJSON, writeJSON, merkle, proofOf };
