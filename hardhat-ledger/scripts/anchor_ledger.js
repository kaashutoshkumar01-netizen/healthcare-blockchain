// Anchor the backend ledger's Merkle root on a blockchain and print the proof of the transaction.
//   local:    npx hardhat node &   then   npx hardhat run scripts/anchor_ledger.js --network localhost
//   Sepolia:  SEPOLIA_RPC_URL=... PRIVATE_KEY=... CONTRACT_ADDRESS=0x... npx hardhat run scripts/anchor_ledger.js --network sepolia
// Without CONTRACT_ADDRESS a new HealthcareLedger is deployed first. If BACKEND_TOKEN (an admin login token) is set,
// the result is also saved in the backend so the web page /app/merkle.html can show it.
const { ethers, network } = require("hardhat");

const EXPLORERS = { 11155111: "https://sepolia.etherscan.io" };

async function main() {
  const backend = process.env.BACKEND_URL || "http://127.0.0.1:8001";
  const m = await (await fetch(backend + "/ledger/merkle")).json();
  if (!m.root || !m.blocks) throw new Error("Backend returned no Merkle root. Is it running at " + backend + "?");
  const [signer] = await ethers.getSigners();
  const chainId = Number((await ethers.provider.getNetwork()).chainId);
  console.log(`Network ${network.name} (chain id ${chainId}), wallet ${signer.address}`);
  console.log(`Ledger: ${m.blocks} blocks, Merkle root ${m.root}`);

  let L;
  if (process.env.CONTRACT_ADDRESS) {
    L = await ethers.getContractAt("HealthcareLedger", process.env.CONTRACT_ADDRESS);
  } else {
    L = await (await ethers.getContractFactory("HealthcareLedger")).deploy();
    await L.waitForDeployment();
    console.log("Deployed HealthcareLedger at", await L.getAddress());
  }
  const address = await L.getAddress();
  try { await (await L.registerStaff(signer.address, 1, "Ledger anchor service", false)).wait(); } catch (e) { /* already registered, or not the owner */ }

  const tx = await L.anchorBatch("0x" + m.root, m.blocks);
  const rc = await tx.wait();
  const block = await ethers.provider.getBlock(rc.blockNumber);
  const fee = rc.gasUsed * rc.gasPrice;
  const out = {
    chain_id: chainId, network: network.name, contract: address, tx_hash: tx.hash, block_number: rc.blockNumber,
    block_hash: block.hash, block_timestamp: block.timestamp, gas_used: rc.gasUsed.toString(), fee_wei: fee.toString(),
    root: m.root, blocks: m.blocks, explorer_url: EXPLORERS[chainId] ? `${EXPLORERS[chainId]}/tx/${tx.hash}` : null,
  };
  console.log("\nANCHORED ON-CHAIN");
  for (const [k, v] of Object.entries(out)) console.log(`  ${k.padEnd(16)} ${v}`);

  if (process.env.BACKEND_TOKEN) {
    const r = await fetch(backend + "/ledger/onchain/anchors", {
      method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + process.env.BACKEND_TOKEN }, body: JSON.stringify(out) });
    console.log(r.ok ? "Saved in the backend." : "Backend did not accept the record: " + r.status + " " + (await r.text()));
  } else {
    console.log("\nTip: set BACKEND_TOKEN (admin login token) to save this anchor in the backend and show it on /app/merkle.html");
  }
}
main().catch((e) => { console.error(e.message || e); process.exit(1); });
