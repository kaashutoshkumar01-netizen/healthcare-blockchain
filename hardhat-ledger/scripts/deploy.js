const { ethers, OUT, writeJSON } = require("./common");
async function main() {
  const [owner, docA, docB, labA, insurer] = await ethers.getSigners();
  const L = await (await ethers.getContractFactory("HealthcareLedger")).connect(owner).deploy({ gasLimit: 16000000 });
  await L.waitForDeployment();
  const address = await L.getAddress();
  // institutions: Hospital A and Hospital B doctors (doctor A may use emergency access), a lab, an insurer
  await (await L.registerStaff(docA.address, 1, "Hospital A", true)).wait();
  await (await L.registerStaff(docB.address, 1, "Hospital B", false)).wait();
  await (await L.registerStaff(labA.address, 2, "Hospital A Lab", false)).wait();
  await (await L.registerStaff(insurer.address, 3, "Insurer One", false)).wait();
  writeJSON("deployment.json", { address, owner: owner.address, docA: docA.address, docB: docB.address, lab: labA.address, insurer: insurer.address });
  console.log("HealthcareLedger deployed at", address, "\nStaff registered: Hospital A doctor, Hospital B doctor, lab, insurer");
}
main().catch(e => { console.error(e); process.exit(1); });
