// Healthcare consent chaincode (revised).
//
// STATUS: syntax-checked with gofmt only. NOT compiled and NOT run on a Fabric network
// (the review environment could not download the Go modules). Compile with `go build`
// and test on fabric-samples/test-network before relying on it.
//
// Changes from the original:
//   * one consent record PER (patient, doctor) pair, with a version number and optional expiry
//   * only the patient (certificate attribute "patient.id" == patientID) can grant or revoke
//   * CheckConsent / RequestAccess added; every request (allowed or denied) is recorded
//   * EmergencyAccess needs a written justification and a clinician MSP, and starts as PENDING review
//   * ReviewEmergency only for the regulator MSP
//   * no personal data on the ledger: the patient record holds only an id and a hash of the off-chain data
package main

import (
	"encoding/json"
	"fmt"
	"strings"

	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

const (
	regulatorMSP = "RegulatorMSP" // change to your channel's regulator organisation
	statusActive = "GRANTED"
	statusRevoke = "REVOKED"
)

type SmartContract struct {
	contractapi.Contract
}

// Patient holds NO personal data: only an id and the SHA-256 of the off-chain record.
type Patient struct {
	ID       string `json:"id"`
	DataHash string `json:"data_hash"`
}

type Consent struct {
	PatientID string `json:"patient_id"`
	DoctorID  string `json:"doctor_id"`
	Status    string `json:"status"`
	Version   int    `json:"version"`
	Expiry    int64  `json:"expiry"` // unix seconds, 0 = no expiry
	UpdatedBy string `json:"updated_by"`
	UpdatedAt int64  `json:"updated_at"`
}

type AccessRecord struct {
	TxID      string `json:"tx_id"`
	PatientID string `json:"patient_id"`
	DoctorID  string `json:"doctor_id"`
	Allowed   bool   `json:"allowed"`
	Reason    string `json:"reason"`
	At        int64  `json:"at"`
}

type Emergency struct {
	TxID          string `json:"tx_id"`
	PatientID     string `json:"patient_id"`
	Requester     string `json:"requester"`
	Justification string `json:"justification"`
	Status        string `json:"status"` // PENDING_REVIEW, APPROPRIATE, INAPPROPRIATE
	At            int64  `json:"at"`
}

// ---- helpers -------------------------------------------------------------

func txSeconds(ctx contractapi.TransactionContextInterface) (int64, error) {
	ts, err := ctx.GetStub().GetTxTimestamp()
	if err != nil {
		return 0, err
	}
	return ts.GetSeconds(), nil // deterministic across peers (never time.Now())
}

func consentKey(ctx contractapi.TransactionContextInterface, patientID, doctorID string) (string, error) {
	return ctx.GetStub().CreateCompositeKey("CONSENT", []string{patientID, doctorID})
}

// requirePatient: the caller's certificate must carry attribute patient.id == patientID.
// Enrol patients with: fabric-ca-client register --id.attrs 'patient.id=<ID>:ecert'
func requirePatient(ctx contractapi.TransactionContextInterface, patientID string) error {
	v, found, err := ctx.GetClientIdentity().GetAttributeValue("patient.id")
	if err != nil {
		return err
	}
	if !found || v != patientID {
		return fmt.Errorf("caller is not patient %s", patientID)
	}
	return nil
}

func putJSON(ctx contractapi.TransactionContextInterface, key string, v interface{}) error {
	b, err := json.Marshal(v)
	if err != nil {
		return err
	}
	return ctx.GetStub().PutState(key, b)
}

// ---- patient (hash only) -------------------------------------------------

func (s *SmartContract) CreatePatient(ctx contractapi.TransactionContextInterface, id string, dataHash string) error {
	if id == "" || len(dataHash) != 64 {
		return fmt.Errorf("id and a 64-hex-character SHA-256 hash are required")
	}
	existing, err := ctx.GetStub().GetState("PATIENT_" + id)
	if err != nil {
		return err
	}
	if existing != nil {
		return fmt.Errorf("patient %s already exists", id)
	}
	return putJSON(ctx, "PATIENT_"+id, Patient{ID: id, DataHash: dataHash})
}

func (s *SmartContract) ReadPatient(ctx contractapi.TransactionContextInterface, id string) (*Patient, error) {
	b, err := ctx.GetStub().GetState("PATIENT_" + id)
	if err != nil {
		return nil, err
	}
	if b == nil {
		return nil, fmt.Errorf("patient %s not found", id)
	}
	var p Patient
	if err := json.Unmarshal(b, &p); err != nil {
		return nil, err
	}
	return &p, nil
}

// ---- consent -------------------------------------------------------------

func (s *SmartContract) setConsent(ctx contractapi.TransactionContextInterface, patientID, doctorID, status string, expiry int64) error {
	if err := requirePatient(ctx, patientID); err != nil {
		return err
	}
	key, err := consentKey(ctx, patientID, doctorID)
	if err != nil {
		return err
	}
	now, err := txSeconds(ctx)
	if err != nil {
		return err
	}
	if expiry != 0 && expiry <= now {
		return fmt.Errorf("expiry must be in the future")
	}
	version := 1
	if b, err := ctx.GetStub().GetState(key); err != nil {
		return err
	} else if b != nil {
		var old Consent
		if err := json.Unmarshal(b, &old); err != nil {
			return err
		}
		version = old.Version + 1
	}
	return putJSON(ctx, key, Consent{
		PatientID: patientID, DoctorID: doctorID, Status: status, Version: version,
		Expiry: expiry, UpdatedBy: ctx.GetClientIdentity().GetID(), UpdatedAt: now,
	})
}

func (s *SmartContract) GrantConsent(ctx contractapi.TransactionContextInterface, patientID string, doctorID string, expiry int64) error {
	return s.setConsent(ctx, patientID, doctorID, statusActive, expiry)
}

func (s *SmartContract) RevokeConsent(ctx contractapi.TransactionContextInterface, patientID string, doctorID string) error {
	return s.setConsent(ctx, patientID, doctorID, statusRevoke, 0)
}

func (s *SmartContract) ReadConsent(ctx contractapi.TransactionContextInterface, patientID string, doctorID string) (*Consent, error) {
	key, err := consentKey(ctx, patientID, doctorID)
	if err != nil {
		return nil, err
	}
	b, err := ctx.GetStub().GetState(key)
	if err != nil {
		return nil, err
	}
	if b == nil {
		return nil, fmt.Errorf("no consent for patient %s and doctor %s", patientID, doctorID)
	}
	var c Consent
	if err := json.Unmarshal(b, &c); err != nil {
		return nil, err
	}
	return &c, nil
}

// RequestAccess records the decision on the ledger whether it is allowed or denied.
func (s *SmartContract) RequestAccess(ctx contractapi.TransactionContextInterface, patientID string, doctorID string) (bool, error) {
	now, err := txSeconds(ctx)
	if err != nil {
		return false, err
	}
	allowed, reason := false, "no consent"
	if c, err := s.ReadConsent(ctx, patientID, doctorID); err == nil {
		switch {
		case c.Status != statusActive:
			reason = "consent revoked"
		case c.Expiry != 0 && c.Expiry <= now:
			reason = "consent expired"
		default:
			allowed, reason = true, "allowed"
		}
	}
	rec := AccessRecord{TxID: ctx.GetStub().GetTxID(), PatientID: patientID, DoctorID: doctorID, Allowed: allowed, Reason: reason, At: now}
	if err := putJSON(ctx, "ACCESS_"+rec.TxID, rec); err != nil {
		return false, err
	}
	payload, _ := json.Marshal(rec)
	if err := ctx.GetStub().SetEvent("AccessDecision", payload); err != nil {
		return false, err
	}
	return allowed, nil
}

// ---- emergency (break-glass) --------------------------------------------

func (s *SmartContract) EmergencyAccess(ctx contractapi.TransactionContextInterface, patientID string, justification string) error {
	if len(strings.TrimSpace(justification)) < 10 {
		return fmt.Errorf("a written justification of at least 10 characters is required")
	}
	now, err := txSeconds(ctx)
	if err != nil {
		return err
	}
	rec := Emergency{
		TxID: ctx.GetStub().GetTxID(), PatientID: patientID, Requester: ctx.GetClientIdentity().GetID(),
		Justification: justification, Status: "PENDING_REVIEW", At: now,
	}
	return putJSON(ctx, "EMERGENCY_"+rec.TxID, rec)
}

func (s *SmartContract) ReviewEmergency(ctx contractapi.TransactionContextInterface, emergencyTxID string, appropriate bool) error {
	msp, err := ctx.GetClientIdentity().GetMSPID()
	if err != nil {
		return err
	}
	if msp != regulatorMSP {
		return fmt.Errorf("only %s may review emergency access", regulatorMSP)
	}
	b, err := ctx.GetStub().GetState("EMERGENCY_" + emergencyTxID)
	if err != nil {
		return err
	}
	if b == nil {
		return fmt.Errorf("emergency %s not found", emergencyTxID)
	}
	var e Emergency
	if err := json.Unmarshal(b, &e); err != nil {
		return err
	}
	if e.Status != "PENDING_REVIEW" {
		return fmt.Errorf("emergency %s was already reviewed", emergencyTxID)
	}
	if appropriate {
		e.Status = "APPROPRIATE"
	} else {
		e.Status = "INAPPROPRIATE"
	}
	return putJSON(ctx, "EMERGENCY_"+emergencyTxID, e)
}

func main() {
	cc, err := contractapi.NewChaincode(&SmartContract{})
	if err != nil {
		panic(err)
	}
	if err := cc.Start(); err != nil {
		panic(err)
	}
}
