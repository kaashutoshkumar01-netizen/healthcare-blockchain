// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title HealthcareLedger
/// @notice Consent, access audit and record-integrity ledger. It stores NO medical data: only ids, hashes and events.
/// Medical records stay off-chain (database / IPFS); the chain keeps a fingerprint (hash) of each record and who was allowed to see it.
contract HealthcareLedger {
    address public immutable owner;                       // the deployer: the network administrator

    enum Role { None, Doctor, Lab, Insurer }
    struct Staff { Role role; string hospital; bool emergency; }
    mapping(address => Staff) public staff;               // institution staff allowed to write
    mapping(bytes32 => address) public patientOwner;      // patientId => the patient's own wallet
    mapping(bytes32 => mapping(address => uint64)) public consentUntil;   // patientId => staff => expiry (unix seconds)

    struct Record { bytes32 patientId; bytes32 dataHash; address writer; uint64 time; }
    mapping(bytes32 => Record) public records;            // recordId => record fingerprint

    struct Batch { bytes32 root; uint32 count; address writer; uint64 time; }
    Batch[] public batches;                               // Merkle roots of many records, anchored in one transaction

    event StaffRegistered(address indexed who, Role role, string hospital, bool emergency);
    event PatientRegistered(bytes32 indexed patientId, address indexed patientWallet);
    event ConsentGranted(bytes32 indexed patientId, address indexed staff, uint64 until);
    event ConsentRevoked(bytes32 indexed patientId, address indexed staff);
    event RecordAnchored(bytes32 indexed patientId, bytes32 indexed recordId, bytes32 dataHash, address indexed writer);
    event AccessGranted(bytes32 indexed patientId, address indexed staff, bytes32 indexed recordId);
    event AccessDenied(bytes32 indexed patientId, address indexed staff, bytes32 indexed recordId);
    event EmergencyAccess(bytes32 indexed patientId, address indexed staff, string reason);
    /// Generic audit event written by the web application (ids and hashes only, never medical data).
    event LedgerEvent(uint256 indexed seq, string eventType, bytes32 indexed subject, bytes32 dataHash, address indexed writer);
    uint256 public eventCount;
    event BatchAnchored(uint256 indexed batchId, bytes32 root, uint32 count, address indexed writer);

    modifier onlyOwner() { require(msg.sender == owner, "only owner"); _; }
    modifier onlyStaff() { require(staff[msg.sender].role != Role.None, "not registered staff"); _; }

    constructor() { owner = msg.sender; }

    function registerStaff(address who, Role role, string calldata hospital, bool emergency) external onlyOwner {
        staff[who] = Staff(role, hospital, emergency);
        emit StaffRegistered(who, role, hospital, emergency);
    }

    /// A patient registers their own id with their own wallet. Only that wallet can grant or revoke consent later.
    function registerPatient(bytes32 patientId) external {
        require(patientOwner[patientId] == address(0), "already registered");
        patientOwner[patientId] = msg.sender;
        emit PatientRegistered(patientId, msg.sender);
    }

    function grantConsent(bytes32 patientId, address who, uint64 until) external {
        require(patientOwner[patientId] == msg.sender, "not your record");
        require(until > block.timestamp, "expiry in the past");
        consentUntil[patientId][who] = until;
        emit ConsentGranted(patientId, who, until);
    }

    function revokeConsent(bytes32 patientId, address who) external {
        require(patientOwner[patientId] == msg.sender, "not your record");
        consentUntil[patientId][who] = 0;
        emit ConsentRevoked(patientId, who);
    }

    function hasConsent(bytes32 patientId, address who) public view returns (bool) {
        return consentUntil[patientId][who] > block.timestamp;
    }

    /// Anchor the fingerprint of one record. Needs the patient's consent for that writer.
    function anchorRecord(bytes32 patientId, bytes32 recordId, bytes32 dataHash) external onlyStaff {
        require(hasConsent(patientId, msg.sender), "no consent");
        require(records[recordId].time == 0, "record exists");
        records[recordId] = Record(patientId, dataHash, msg.sender, uint64(block.timestamp));
        emit RecordAnchored(patientId, recordId, dataHash, msg.sender);
    }

    /// Request access. A refusal is NOT a revert: the refusal is itself written to the ledger.
    function requestAccess(bytes32 patientId, bytes32 recordId) external onlyStaff returns (bool) {
        if (hasConsent(patientId, msg.sender)) { emit AccessGranted(patientId, msg.sender, recordId); return true; }
        emit AccessDenied(patientId, msg.sender, recordId);
        return false;
    }

    /// Break-glass access: only staff flagged for emergencies, always logged with the reason.
    function emergencyAccess(bytes32 patientId, string calldata reason) external onlyStaff {
        require(staff[msg.sender].emergency, "not emergency-enabled");
        require(bytes(reason).length >= 10, "reason too short");
        emit EmergencyAccess(patientId, msg.sender, reason);
    }

    /// True only if the off-chain data hashes to exactly the fingerprint that was anchored.
    function verifyRecord(bytes32 recordId, bytes32 dataHash) external view returns (bool) {
        Record memory r = records[recordId];
        return r.time != 0 && r.dataHash == dataHash;
    }

    /// Anchor the Merkle root of many records at once.
    function anchorBatch(bytes32 root, uint32 count) external onlyStaff {
        batches.push(Batch(root, count, msg.sender, uint64(block.timestamp)));
        emit BatchAnchored(batches.length - 1, root, count, msg.sender);
    }

    function recordEvent(string calldata eventType, bytes32 subject, bytes32 dataHash) external onlyStaff {
        require(bytes(eventType).length > 0 && bytes(eventType).length <= 64, "bad event type");
        eventCount += 1;
        emit LedgerEvent(eventCount, eventType, subject, dataHash, msg.sender);
    }

    function batchCount() external view returns (uint256) { return batches.length; }

    /// Merkle proof check (sorted pairs). Proves one record is inside an anchored root without revealing the others.
    function verifyProof(bytes32[] calldata proof, bytes32 root, bytes32 leaf) public pure returns (bool) {
        bytes32 h = leaf;
        for (uint256 i = 0; i < proof.length; i++) {
            bytes32 p = proof[i];
            h = h < p ? keccak256(abi.encodePacked(h, p)) : keccak256(abi.encodePacked(p, h));
        }
        return h == root;
    }

    /// Verify one ledger block against an anchored root using the SAME hashing as the backend (sha256, 0x00 leaf / 0x01 node prefix).
    /// siblings[i] is the hash next to our running hash at level i; siblingIsLeft[i] says it sits on the left.
    function verifyLedgerProof(bytes32 blockHash, bytes32[] calldata siblings, bool[] calldata siblingIsLeft, bytes32 root)
        public pure returns (bool)
    {
        require(siblings.length == siblingIsLeft.length, "length mismatch");
        bytes32 h = sha256(abi.encodePacked(bytes1(0x00), blockHash));
        for (uint256 i = 0; i < siblings.length; i++) {
            h = siblingIsLeft[i]
                ? sha256(abi.encodePacked(bytes1(0x01), siblings[i], h))
                : sha256(abi.encodePacked(bytes1(0x01), h, siblings[i]));
        }
        return h == root;
    }

    /// Is this root one of the anchored batches? Returns (found, batchIndex).
    function findBatch(bytes32 root) external view returns (bool, uint256) {
        for (uint256 i = batches.length; i > 0; i--) {
            if (batches[i - 1].root == root) return (true, i - 1);
        }
        return (false, 0);
    }
}
