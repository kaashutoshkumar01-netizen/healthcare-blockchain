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
});
