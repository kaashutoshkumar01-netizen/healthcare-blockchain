const assert = require("assert");
const { ethers } = require("hardhat");
const keccak = (s) => ethers.id(s);
describe("HealthcareLedger", () => {
  let L, owner, docA, docB, patient, other;
  const P = keccak("PATIENT:T1"), R = keccak("RECORD:T1"), H = keccak("row-1");
  beforeEach(async () => {
    [owner, docA, docB, patient, other] = await ethers.getSigners();
    L = await (await ethers.getContractFactory("HealthcareLedger")).deploy();
    await L.registerStaff(docA.address, 1, "Hospital A", true); await L.registerStaff(docB.address, 1, "Hospital B", false);
    await L.connect(patient).registerPatient(P);
  });
  const until = async () => (await ethers.provider.getBlock("latest")).timestamp + 1000;
  it("only the patient's wallet can grant consent", async () => {
    await assert.rejects(L.connect(other).grantConsent(P, docA.address, await until()), /not your record/);
    await L.connect(patient).grantConsent(P, docA.address, await until()); assert.equal(await L.hasConsent(P, docA.address), true);
  });
  it("record anchoring needs consent, and cannot be overwritten", async () => {
    await assert.rejects(L.connect(docA).anchorRecord(P, R, H), /no consent/);
    await L.connect(patient).grantConsent(P, docA.address, await until());
    await L.connect(docA).anchorRecord(P, R, H);
    await assert.rejects(L.connect(docA).anchorRecord(P, R, keccak("other")), /record exists/);
    assert.equal(await L.verifyRecord(R, H), true); assert.equal(await L.verifyRecord(R, keccak("edited")), false);
  });
  it("a refusal is written to the ledger, not reverted", async () => {
    const tx = await L.connect(docB).requestAccess(P, R); const rc = await tx.wait();
    assert.equal(L.interface.parseLog(rc.logs[0]).name, "AccessDenied");
    await L.connect(patient).grantConsent(P, docB.address, await until());
    const rc2 = await (await L.connect(docB).requestAccess(P, R)).wait(); assert.equal(L.interface.parseLog(rc2.logs[0]).name, "AccessGranted");
  });
  it("consent expires and can be revoked", async () => {
    await L.connect(patient).grantConsent(P, docA.address, await until());
    await L.connect(patient).revokeConsent(P, docA.address); assert.equal(await L.hasConsent(P, docA.address), false);
    await L.connect(patient).grantConsent(P, docA.address, await until());
    await ethers.provider.send("evm_increaseTime", [2000]); await ethers.provider.send("evm_mine"); assert.equal(await L.hasConsent(P, docA.address), false);
  });
  it("emergency access: only enabled staff, with a real reason", async () => {
    await assert.rejects(L.connect(docB).emergencyAccess(P, "Patient unconscious in ER"), /not emergency-enabled/);
    await assert.rejects(L.connect(docA).emergencyAccess(P, "short"), /reason too short/);
    await L.connect(docA).emergencyAccess(P, "Patient unconscious in ER");
  });
  it("only registered staff can write; only the owner registers staff", async () => {
    await assert.rejects(L.connect(other).requestAccess(P, R), /not registered staff/);
    await assert.rejects(L.connect(other).registerStaff(other.address, 1, "X", false), /only owner/);
  });
  it("Merkle proof: valid for the real leaf, invalid for an edited one", async () => {
    const leaves = [1, 2, 3, 4, 5].map((i) => keccak("row-" + i));
    const hp = (a, b) => (a.toLowerCase() < b.toLowerCase() ? ethers.keccak256(ethers.concat([a, b])) : ethers.keccak256(ethers.concat([b, a])));
    const l1 = [hp(leaves[0], leaves[1]), hp(leaves[2], leaves[3]), leaves[4]], l2 = [hp(l1[0], l1[1]), l1[2]], root = hp(l2[0], l2[1]);
    const proof = [leaves[1], l1[1], l1[2]];
    assert.equal(await L.verifyProof(proof, root, leaves[0]), true);
    assert.equal(await L.verifyProof(proof, root, keccak("edited")), false);
  });

  it("a backend Merkle proof verifies on-chain (sha256, prefixed leaf/node) and a tampered one fails", async () => {
    const crypto = require("crypto");
    const sha = (b) => crypto.createHash("sha256").update(b).digest();
    const blocks = ["aa".repeat(32), "bb".repeat(32), "cc".repeat(32)].map((h) => Buffer.from(h, "hex"));
    const leaf = (b) => sha(Buffer.concat([Buffer.from([0]), b])), node = (l, r) => sha(Buffer.concat([Buffer.from([1]), l, r]));
    const l = blocks.map(leaf), n01 = node(l[0], l[1]), n2 = node(l[2], l[2]);   // odd node is paired with itself
    const root = node(n01, n2);
    const hex = (b) => "0x" + b.toString("hex");
    await L.connect(docA).anchorBatch(hex(root), 3);
    assert.deepEqual((await L.findBatch(hex(root))).map(String), ["true", "0"]);
    assert.deepEqual((await L.findBatch(hex(sha(Buffer.from("x"))))).map(String), ["false", "0"]);
    // proof for block 1: sibling l[0] on the left, then n2 on the right
    assert.equal(await L.verifyLedgerProof(hex(blocks[1]), [hex(l[0]), hex(n2)], [true, false], hex(root)), true);
    assert.equal(await L.verifyLedgerProof(hex(blocks[0]), [hex(l[0]), hex(n2)], [true, false], hex(root)), false);
    await assert.rejects(L.verifyLedgerProof(hex(blocks[1]), [hex(l[0])], [true, false], hex(root)), /length mismatch/);
  });
});
