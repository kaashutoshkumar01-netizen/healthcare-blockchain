require("@nomicfoundation/hardhat-ethers");
const { subtask } = require("hardhat/config");
const { TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD } = require("hardhat/builtin-tasks/task-names");

// Normal machines download the Solidity compiler automatically. If the machine has no internet (or the compiler
// site is blocked), run with OFFLINE_SOLC=1 to use the compiler that npm installed (the "solc" package).
if (process.env.OFFLINE_SOLC === "1") {
  subtask(TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD, async () => ({
    compilerPath: require.resolve("solc/soljson.js"), isSolcJs: true, version: "0.8.24", longVersion: "0.8.24+commit.e11b9ed9",
  }));
}

module.exports = {
  solidity: { version: "0.8.24", settings: { evmVersion: "paris", optimizer: { enabled: true, runs: 200 } } },
  networks: {
    // identical start date on every node => identical genesis block, so replicated nodes can be compared hash by hash
    hardhat: { initialDate: "2026-01-01T00:00:00Z", chainId: 31337 },
    // `npx hardhat node` listens here. Every transaction becomes its own block (automine), which is ideal for a live demo.
    // Public test network (real transactions visible on https://sepolia.etherscan.io). Needs SEPOLIA_RPC_URL + PRIVATE_KEY of a throw-away wallet funded from a faucet. Never use a wallet with real money.
    ...(process.env.SEPOLIA_RPC_URL && process.env.PRIVATE_KEY
      ? { sepolia: { url: process.env.SEPOLIA_RPC_URL, chainId: 11155111, accounts: [process.env.PRIVATE_KEY] } } : {}),
    localhost: {
      gas: 16000000, url: process.env.HARDHAT_URL || "http://127.0.0.1:18545" },
  },
};
