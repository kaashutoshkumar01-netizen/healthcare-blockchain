'use strict';

const { Contract } = require('fabric-contract-api');

/**
 * HealthcareContract
 * --------------------
 * Real Hyperledger Fabric chaincode (smart contract) implementing the
 * Cross-Border Consent Protocol (CBCP) on an actual distributed ledger.
 *
 * Every function here runs identically on every peer that endorses the
 * transaction (per the channel's endorsement policy), and the result is
 * ordered and committed to the real ledger by the Raft ordering service --
 * this is genuine distributed consensus, not a single process.
 *
 * State model on the ledger, per patient:
 * {
 *   docType: "consent",
 *   patientId: "P001",
 *   version: 3,
 *   approvedHospitals: ["HospitalA", "HospitalB"],
 *   revoked: false
 * }
 *
 * Medical records store only metadata + an off-chain content hash:
 * {
 *   docType: "record",
 *   patientId: "P001",
 *   recordId: "R001",
 *   hospital: "HospitalA",
 *   cid: "QmXYZ123...",      // off-chain IPFS/MinIO pointer
 *   hash: "sha256:abc123...", // integrity check for the off-chain payload
 *   consentVersionAtWrite: 3
 * }
 */
class HealthcareContract extends Contract {

    // -------------------------------------------------------------
    // Patient & Consent Management
    // -------------------------------------------------------------

    async RegisterPatient(ctx, patientId, initialApprovedHospitalsJson) {
        const exists = await this._assetExists(ctx, patientId);
        if (exists) {
            throw new Error(`Patient ${patientId} is already registered`);
        }
        const approvedHospitals = JSON.parse(initialApprovedHospitalsJson || '[]');
        const consent = {
            docType: 'consent',
            patientId,
            version: 1,
            approvedHospitals,
            revoked: false,
            homeHospital: this._callerOrg(ctx),
            updatedBy: ctx.clientIdentity.getID(),
            updatedAt: this._now(ctx),
        };
        await ctx.stub.putState(this._consentKey(patientId), Buffer.from(JSON.stringify(consent)));

        // Immutable audit trail entry -- every state change also gets logged
        await this._logAudit(ctx, patientId, 'REGISTER_PATIENT', { approvedHospitals });
        return JSON.stringify(consent);
    }

    async GrantConsent(ctx, patientId, hospitalId) {
        this._requirePatient(ctx, patientId);
        const consent = await this._getConsent(ctx, patientId);
        if (!consent.approvedHospitals.includes(hospitalId)) {
            consent.approvedHospitals.push(hospitalId);
        }
        consent.version += 1;
        consent.updatedBy = ctx.clientIdentity.getID();
        consent.updatedAt = this._now(ctx);
        await ctx.stub.putState(this._consentKey(patientId), Buffer.from(JSON.stringify(consent)));
        await this._logAudit(ctx, patientId, 'GRANT_CONSENT', { hospitalId, newVersion: consent.version });
        return JSON.stringify(consent);
    }

    async RevokeConsent(ctx, patientId, hospitalId) {
        this._requirePatient(ctx, patientId);
        const consent = await this._getConsent(ctx, patientId);
        consent.approvedHospitals = consent.approvedHospitals.filter(h => h !== hospitalId);
        consent.version += 1; // version bump invalidates any cached/old approval instantly
        consent.updatedBy = ctx.clientIdentity.getID();
        consent.updatedAt = this._now(ctx);
        await ctx.stub.putState(this._consentKey(patientId), Buffer.from(JSON.stringify(consent)));
        await this._logAudit(ctx, patientId, 'REVOKE_CONSENT', { hospitalId, newVersion: consent.version });
        return JSON.stringify(consent);
    }

    // -------------------------------------------------------------
    // Medical Records (on-chain metadata only -- large files stay off-chain)
    // -------------------------------------------------------------

    async CreateMedicalRecord(ctx, patientId, recordId, cid, hash) {
        const hospital = this._callerOrg(ctx);
        const consent = await this._getConsent(ctx, patientId);
        if (!this._isApproved(consent, hospital)) {
            throw new Error(`Hospital ${hospital} is not approved by patient ${patientId}`);
        }

        const key = this._recordKey(patientId, recordId);
        const existing = await ctx.stub.getState(key);

        if (existing && existing.length > 0) {
            throw new Error(`Record ${recordId} already exists for patient ${patientId}`);
        }

        const record = {
            docType: 'record',
            patientId,
            recordId,
            hospital,
            cid,          // off-chain storage pointer (IPFS/MinIO)
            hash,         // sha256 of the off-chain payload, for tamper checks
            consentVersionAtWrite: consent.version,
            createdAt: this._now(ctx),
        };
        await ctx.stub.putState(key, Buffer.from(JSON.stringify(record)));
        await this._logAudit(ctx, patientId, 'CREATE_RECORD', { recordId, hospital, cid });
        return JSON.stringify(record);
    }

    async UpdateMedicalRecord(ctx, patientId, recordId, newCid, newHash) {
        const key = this._recordKey(patientId, recordId);
        const existing = await ctx.stub.getState(key);
        if (!existing || existing.length === 0) {
            throw new Error(`Record ${recordId} for patient ${patientId} not found`);
        }
        const record = JSON.parse(existing.toString());
        record.cid = newCid;
        record.hash = newHash;
        record.updatedAt = this._now(ctx);
        await ctx.stub.putState(key, Buffer.from(JSON.stringify(record)));
        await this._logAudit(ctx, patientId, 'UPDATE_RECORD', { recordId, newCid });
        return JSON.stringify(record);
    }

    // -------------------------------------------------------------
    // Cross-Border Access -- this is the CBCP compatibility check,
    // enforced by chaincode logic and endorsed by the channel's peers
    // -------------------------------------------------------------

    async RequestCrossBorderAccess(ctx, patientId, requestingHospital, recordId) {
        const consent = await this._getConsent(ctx, patientId);

        // The hospital is taken from the caller's certificate, never trusted from the argument.
        const caller = this._callerOrg(ctx);
        if (requestingHospital && requestingHospital !== caller && requestingHospital + 'MSP' !== ctx.clientIdentity.getMSPID()) {
            throw new Error(`Caller ${ctx.clientIdentity.getMSPID()} cannot request access on behalf of ${requestingHospital}`);
        }

        // Compatibility check. A DENIAL IS RETURNED, NOT THROWN: in Fabric a thrown error
        // discards every write of the transaction, so the audit entry of a denial would be lost.
        if (consent.revoked || !this._isApproved(consent, caller)) {
            await this._logAudit(ctx, patientId, 'ACCESS_DENIED', {
                requestingHospital: caller,
                recordId,
                consentVersion: consent.version,
                reason: consent.revoked
                    ? 'consent_revoked'
                    : 'hospital_not_approved',
            });
            return JSON.stringify({ allowed: false, reason: 'not on current approved list', consentVersion: consent.version });
        }

        const recordBytes = await ctx.stub.getState(this._recordKey(patientId, recordId));
        if (!recordBytes || recordBytes.length === 0) {
            throw new Error(`Record ${recordId} not found for patient ${patientId}`);
        }
        const record = JSON.parse(recordBytes.toString());

        await this._logAudit(ctx, patientId, 'ACCESS_GRANTED', { requestingHospital: caller, recordId, consentVersion: consent.version });

        // Only metadata (cid + hash) is returned -- the caller fetches the
        // actual file from off-chain storage (IPFS/MinIO) and verifies it
        // against `hash` themselves.
        return JSON.stringify({ allowed: true, cid: record.cid, hash: record.hash, consentVersion: consent.version });
    }

    // -------------------------------------------------------------
    // Generic audit event (used by the FastAPI backend to mirror its ledger on Fabric).
    // The payload must contain ids and event types only, never names or diagnoses.
    // -------------------------------------------------------------

    async RecordEvent(ctx, eventType, payloadJson) {
        if (!eventType || eventType.length > 64) {
            throw new Error('eventType is required (max 64 characters)');
        }
        let data;
        try { data = JSON.parse(payloadJson || '{}'); } catch (e) { throw new Error('payload must be valid JSON'); }
        const txId = ctx.stub.getTxID();
        const entry = {
            docType: 'event',
            type: eventType,
            data,
            performedBy: ctx.clientIdentity.getMSPID(),
            txId,
            timestamp: this._now(ctx),
        };
        await ctx.stub.putState(ctx.stub.createCompositeKey('event', [eventType, txId]), Buffer.from(JSON.stringify(entry)));
        return JSON.stringify(entry);
    }

    async GetEvents(ctx, eventType) {
        const iterator = await ctx.stub.getStateByPartialCompositeKey('event', eventType ? [eventType] : []);
        const results = [];
        let res = await iterator.next();
        while (!res.done) {
            results.push(JSON.parse(res.value.value.toString()));
            res = await iterator.next();
        }
        await iterator.close();
        return JSON.stringify(results);
    }

    // -------------------------------------------------------------
    // Read-only queries
    // -------------------------------------------------------------

    async GetConsent(ctx, patientId) {
        const consent = await this._getConsent(ctx, patientId);
        return JSON.stringify(consent);
    }

    async GetAuditLog(ctx, patientId) {
        const iterator = await ctx.stub.getStateByPartialCompositeKey('audit', [patientId]);
        const results = [];
        let res = await iterator.next();
        while (!res.done) {
            results.push(JSON.parse(res.value.value.toString()));
            res = await iterator.next();
        }
        await iterator.close();
        return JSON.stringify(results);
    }

    // -------------------------------------------------------------
    // Internal helpers
    // -------------------------------------------------------------

    _consentKey(patientId) {
        return `CONSENT_${patientId}`;
    }

    _recordKey(patientId, recordId) {
        return `RECORD_${patientId}_${recordId}`;
    }

    _now(ctx) {
        // Transaction timestamp: identical on every endorsing peer (new Date() would differ and break endorsement).
        const sec = ctx.stub.getTxTimestamp().seconds;
        const n = typeof sec === 'number' ? sec : (sec.toNumber ? sec.toNumber() : Number(sec));
        return new Date(n * 1000).toISOString();
    }

    _requirePatient(ctx, patientId) {
        // Only the patient may change consent. The patient's Fabric certificate must carry the attribute
        // patient.id=<patientId> (register the user in Fabric CA with --id.attrs 'patient.id=<ID>:ecert').
        const attr = ctx.clientIdentity.getAttributeValue('patient.id');
        if (attr !== patientId) {
            throw new Error(`Caller is not patient ${patientId}`);
        }
    }

    _isApproved(consent, hospital) {
        // hospital is the MSP id, e.g. "HospitalAMSP"; consent lists names, e.g. "HospitalA"
        const name = String(hospital).replace(/MSP$/, '');
        return consent.homeHospital === hospital || consent.approvedHospitals.includes(name) || consent.approvedHospitals.includes(hospital);
    }

    _callerOrg(ctx) {
        // Derives the calling organization from its Fabric MSP ID
        // (e.g. "HospitalAMSP") -- this is real identity, backed by the
        // certificate the caller authenticated with via Fabric CA.
        return ctx.clientIdentity.getMSPID();
    }

    async _assetExists(ctx, patientId) {
        const data = await ctx.stub.getState(this._consentKey(patientId));
        return data && data.length > 0;
    }

    async _getConsent(ctx, patientId) {
        const data = await ctx.stub.getState(this._consentKey(patientId));
        if (!data || data.length === 0) {
            throw new Error(`No consent record found for patient ${patientId}`);
        }
        return JSON.parse(data.toString());
    }

    async _logAudit(ctx, patientId, action, details) {
        const txId = ctx.stub.getTxID();
        const timestamp = ctx.stub.getTxTimestamp();
        const compositeKey = ctx.stub.createCompositeKey('audit', [patientId, txId]);
        const entry = {
            docType: 'audit',
            patientId,
            action,
            details,
            performedBy: ctx.clientIdentity.getMSPID(),
            txId,
            timestamp: this._now(ctx),
        };
        await ctx.stub.putState(compositeKey, Buffer.from(JSON.stringify(entry)));
    }
}

module.exports = HealthcareContract;
