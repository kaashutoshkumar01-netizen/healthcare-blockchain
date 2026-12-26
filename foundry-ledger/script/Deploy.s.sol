// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {HealthcareLedger} from "../src/HealthcareLedger.sol";

interface Vm {
    function envUint(string calldata) external returns (uint256);
    function startBroadcast(uint256) external;
    function stopBroadcast() external;
}

/// forge script script/Deploy.s.sol --rpc-url $RPC --broadcast
/// The key is read from the PRIVATE_KEY environment variable only. Nothing is stored in the repository.
contract Deploy {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    event Deployed(address ledger);
    function run() external {
        uint256 pk = vm.envUint("PRIVATE_KEY");
        vm.startBroadcast(pk);
        HealthcareLedger L = new HealthcareLedger();
        vm.stopBroadcast();
        emit Deployed(address(L));
    }
}
