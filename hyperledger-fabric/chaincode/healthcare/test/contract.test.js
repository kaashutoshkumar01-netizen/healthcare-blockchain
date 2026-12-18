// Logic test with a MOCK Fabric context (no network). Run: npm install && npm test
'use strict';
const assert = require('assert');
const HealthcareContract = require('../lib/healthcareContract');

function makeLedger() {
    const state = new Map();
    let tx = 0;
    return {
        state,
        ctx(msp, attrs = {}) {
            tx += 1;
            return {
                stub: {
                    getState: async k => (state.has(k) ? Buffer.from(state.get(k)) : Buffer.alloc(0)),
                    putState: async (k, v) => { state.set(k, v.toString()); },
                    getTxID: () => `tx${tx}`,
                    getTxTimestamp: () => ({ seconds: { toNumber: () => 1700000000 + tx }, nanos: 0 }),
                    createCompositeKey: (t, a) => `\u0000${t}\u0000${a.join('\u0000')}\u0000`,
                    getStateByPartialCompositeKey: async (t, a) => {
                        const prefix = `\u0000${t}\u0000${a.join('\u0000')}\u0000`;
                        const items = [...state.entries()].filter(([k]) => k.startsWith(prefix));
                        let i = 0;
                        return { next: async () => (i < items.length ? { done: false, value: { value: Buffer.from(items[i++][1]) } } : { done: true }), close: async () => {} };
                    },
                },
                clientIdentity: { getMSPID: () => msp, getID: () => `id-of-${msp}`, getAttributeValue: n => attrs[n] || null },
            };
        },
    };
}

(async () => {
    const c = new HealthcareContract();
    const L = makeLedger();
    const P = 'P001';
    const patient = () => L.ctx('PatientMSP', { 'patient.id': P });

    await c.RegisterPatient(L.ctx('HospitalAMSP'), P, '[]');
    await assert.rejects(() => c.RegisterPatient(L.ctx('HospitalAMSP'), P, '[]'), /already registered/);

    // only the patient may change consent
    await assert.rejects(() => c.GrantConsent(L.ctx('HospitalBMSP'), P, 'HospitalB'), /not patient/);
    await assert.rejects(() => c.GrantConsent(L.ctx('HospitalBMSP', { 'patient.id': 'P999' }), P, 'HospitalB'), /not patient/);

    // hospital B cannot create a record before it is approved
    await assert.rejects(() => c.CreateMedicalRecord(L.ctx('HospitalBMSP'), P, 'R1', 'cid', 'h'), /not approved/);
    // home hospital can
    await c.CreateMedicalRecord(L.ctx('HospitalAMSP'), P, 'R1', 'cid1', 'sha256:abc');

    // A patient record ID must be unique.
    await assert.rejects(
        () => c.CreateMedicalRecord(L.ctx('HospitalAMSP'), P, 'R1', 'cid2', 'sha256:duplicate'),
        /already exists/
    );

    // before consent: denial is RETURNED and the audit entry is stored (a throw would lose it)
    let r = JSON.parse(await c.RequestCrossBorderAccess(L.ctx('HospitalBMSP'), P, 'HospitalB', 'R1'));
    assert.strictEqual(r.allowed, false);

    // hospital cannot claim to be another hospital
    await assert.rejects(() => c.RequestCrossBorderAccess(L.ctx('HospitalBMSP'), P, 'HospitalA', 'R1'), /on behalf/);

    // patient grants, access works, version bumps
    await c.GrantConsent(patient(), P, 'HospitalB');
    r = JSON.parse(await c.RequestCrossBorderAccess(L.ctx('HospitalBMSP'), P, 'HospitalB', 'R1'));
    assert.strictEqual(r.allowed, true); assert.strictEqual(r.cid, 'cid1'); assert.strictEqual(r.consentVersion, 2);

    // revoke blocks again
    await c.RevokeConsent(patient(), P, 'HospitalB');
    r = JSON.parse(await c.RequestCrossBorderAccess(L.ctx('HospitalBMSP'), P, 'HospitalB', 'R1'));
    assert.strictEqual(r.allowed, false); assert.strictEqual(r.consentVersion, 3);

    // audit trail has every attempt, allowed and denied
    const audit = JSON.parse(await c.GetAuditLog(L.ctx('HospitalAMSP'), P));
    const actions = audit.map(a => a.action);
    for (const a of ['REGISTER_PATIENT', 'GRANT_CONSENT', 'REVOKE_CONSENT', 'CREATE_RECORD', 'ACCESS_GRANTED']) assert.ok(actions.includes(a), a);
    assert.strictEqual(actions.filter(a => a === 'ACCESS_DENIED').length, 2);

    const denied = audit.filter(a => a.action === 'ACCESS_DENIED');
    assert.strictEqual(denied[0].details.consentVersion, 1);
    assert.strictEqual(denied[0].details.reason, 'hospital_not_approved');
    assert.strictEqual(denied[1].details.consentVersion, 3);
    assert.strictEqual(denied[1].details.reason, 'hospital_not_approved');

    // timestamps are deterministic (derived from the transaction, not the clock)
    assert.ok(audit.every(a => /^2023-11-14T/.test(a.timestamp)));
    // generic event mirror
    const ev = JSON.parse(await c.RecordEvent(L.ctx('HospitalAMSP'), 'CONSENT_GRANTED', '{"patient_id":1,"doctor_id":2}'));
    assert.strictEqual(ev.type, 'CONSENT_GRANTED'); assert.strictEqual(ev.data.patient_id, 1);
    await assert.rejects(() => c.RecordEvent(L.ctx('HospitalAMSP'), 'X', 'not json'), /valid JSON/);
    assert.strictEqual(JSON.parse(await c.GetEvents(L.ctx('HospitalAMSP'), 'CONSENT_GRANTED')).length, 1);
    console.log('chaincode logic tests: ALL PASSED (' + actions.length + ' audit entries)');
})().catch(e => { console.error('FAILED:', e.message); process.exit(1); });
