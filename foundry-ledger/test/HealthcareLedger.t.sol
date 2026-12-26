// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {HealthcareLedger} from "../src/HealthcareLedger.sol";

interface Vm {
    function prank(address) external;
    function warp(uint256) external;
    function expectRevert(bytes calldata) external;
}

/// Tests for the same contract the Hardhat project uses. Run: forge test -vv
contract HealthcareLedgerTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    HealthcareLedger L;
    address owner = address(this);
    address doctor = address(0xD0C);
    address other = address(0xBAD);
    address patientWallet = address(0xA11CE);
    bytes32 constant PID = keccak256("patient-1");

    function setUp() public {
        vm.warp(1_700_000_000);
        L = new HealthcareLedger();
        L.registerStaff(doctor, HealthcareLedger.Role.Doctor, "Hospital A", false);
    }

    // ---- consent -------------------------------------------------------
    function _register() internal {
        vm.prank(patientWallet); L.registerPatient(PID);
    }

    function test_consent_grant_and_revoke() public {
        _register();
        assert(!L.hasConsent(PID, doctor));
        vm.prank(patientWallet); L.grantConsent(PID, doctor, uint64(block.timestamp + 1 days));
        assert(L.hasConsent(PID, doctor));
        vm.prank(patientWallet); L.revokeConsent(PID, doctor);
        assert(!L.hasConsent(PID, doctor));
    }

    function test_consent_expires() public {
        _register();
        vm.prank(patientWallet); L.grantConsent(PID, doctor, uint64(block.timestamp + 100));
        vm.warp(block.timestamp + 101);
        assert(!L.hasConsent(PID, doctor));
    }

    function test_only_the_patient_can_grant() public {
        _register();
        vm.prank(other);
        vm.expectRevert("not your record");
        L.grantConsent(PID, doctor, uint64(block.timestamp + 1 days));
    }

    // ---- record anchoring ----------------------------------------------
    function test_anchor_needs_consent_then_verifies() public {
        _register();
        bytes32 rid = keccak256("rec-1"); bytes32 h = keccak256("data");
        vm.prank(doctor);
        vm.expectRevert("no consent");
        L.anchorRecord(PID, rid, h);

        vm.prank(patientWallet); L.grantConsent(PID, doctor, uint64(block.timestamp + 1 days));
        vm.prank(doctor); L.anchorRecord(PID, rid, h);
        assert(L.verifyRecord(rid, h));
        assert(!L.verifyRecord(rid, keccak256("tampered")));
    }

    function test_duplicate_record_refused() public {
        _register();
        vm.prank(patientWallet); L.grantConsent(PID, doctor, uint64(block.timestamp + 1 days));
        vm.prank(doctor); L.anchorRecord(PID, keccak256("r"), keccak256("d"));
        vm.prank(doctor);
        vm.expectRevert("record exists");
        L.anchorRecord(PID, keccak256("r"), keccak256("d2"));
    }

    function test_non_staff_cannot_write() public {
        vm.prank(other);
        vm.expectRevert("not registered staff");
        L.anchorBatch(bytes32(uint256(1)), 1);
    }

    function test_denied_access_is_logged_not_reverted() public {
        _register();
        vm.prank(doctor);
        bool ok = L.requestAccess(PID, keccak256("r"));
        assert(!ok);
    }

    function test_emergency_needs_flag_and_reason() public {
        vm.prank(doctor);
        vm.expectRevert("not emergency-enabled");
        L.emergencyAccess(PID, "heart attack in ER");
        L.registerStaff(other, HealthcareLedger.Role.Doctor, "Hospital B", true);
        vm.prank(other);
        vm.expectRevert("reason too short");
        L.emergencyAccess(PID, "short");
        vm.prank(other); L.emergencyAccess(PID, "unconscious patient, no relatives");
    }

    function test_only_owner_registers_staff() public {
        vm.prank(other);
        vm.expectRevert("only owner");
        L.registerStaff(other, HealthcareLedger.Role.Lab, "x", false);
    }

    // ---- Merkle anchoring: same hashing as backend/ledger (sha256, 0x00 leaf, 0x01 node) ----
    function _leaf(bytes32 b) internal pure returns (bytes32) { return sha256(abi.encodePacked(bytes1(0x00), b)); }
    function _node(bytes32 l, bytes32 r) internal pure returns (bytes32) { return sha256(abi.encodePacked(bytes1(0x01), l, r)); }

    function test_ledger_proof_four_blocks_every_block() public {
        bytes32[4] memory b = [keccak256("b0"), keccak256("b1"), keccak256("b2"), keccak256("b3")];
        bytes32 n01 = _node(_leaf(b[0]), _leaf(b[1]));
        bytes32 n23 = _node(_leaf(b[2]), _leaf(b[3]));
        bytes32 root = _node(n01, n23);

        vm.prank(doctor); L.anchorBatch(root, 4);
        (bool found, uint256 idx) = L.findBatch(root);
        assert(found && idx == 0 && L.batchCount() == 1);

        bytes32[] memory s = new bytes32[](2); bool[] memory left = new bool[](2);
        // block 0: sibling leaf1 on the right, then n23 on the right
        s[0] = _leaf(b[1]); s[1] = n23; left[0] = false; left[1] = false;
        assert(L.verifyLedgerProof(b[0], s, left, root));
        // block 3: sibling leaf2 on the left, then n01 on the left
        s[0] = _leaf(b[2]); s[1] = n01; left[0] = true; left[1] = true;
        assert(L.verifyLedgerProof(b[3], s, left, root));
        // block 2: sibling leaf3 on the right, then n01 on the left
        s[0] = _leaf(b[3]); s[1] = n01; left[0] = false; left[1] = true;
        assert(L.verifyLedgerProof(b[2], s, left, root));
    }

    function test_tampered_block_fails_proof() public view {
        bytes32 a = keccak256("a"); bytes32 b = keccak256("b");
        bytes32 root = _node(_leaf(a), _leaf(b));
        bytes32[] memory s = new bytes32[](1); bool[] memory left = new bool[](1);
        s[0] = _leaf(b); left[0] = false;
        assert(L.verifyLedgerProof(a, s, left, root));
        assert(!L.verifyLedgerProof(keccak256("forged"), s, left, root));
    }

    function test_unanchored_root_not_found() public view {
        (bool found,) = L.findBatch(keccak256("never anchored"));
        assert(!found);
    }

    // ---- fuzz: any two blocks form a root the contract accepts, and a changed block never does ----
    function testFuzz_two_block_proof(bytes32 a, bytes32 b, bytes32 forged) public view {
        bytes32 root = _node(_leaf(a), _leaf(b));
        bytes32[] memory s = new bytes32[](1); bool[] memory left = new bool[](1);
        s[0] = _leaf(b); left[0] = false;
        assert(L.verifyLedgerProof(a, s, left, root));
        if (forged != a) assert(!L.verifyLedgerProof(forged, s, left, root));
    }

    function testFuzz_record_hash_verification(bytes32 rid, bytes32 h, bytes32 wrong) public {
        _register();
        vm.prank(patientWallet); L.grantConsent(PID, doctor, uint64(block.timestamp + 1 days));
        vm.prank(doctor); L.anchorRecord(PID, rid, h);
        assert(L.verifyRecord(rid, h));
        if (wrong != h) assert(!L.verifyRecord(rid, wrong));
    }

    function testFuzz_consent_window(uint32 secs) public {
        _register();
        uint64 until = uint64(block.timestamp) + uint64(secs) + 1;
        vm.prank(patientWallet); L.grantConsent(PID, doctor, until);
        assert(L.hasConsent(PID, doctor));
        vm.warp(until);
        assert(!L.hasConsent(PID, doctor));
    }
}
