from blockchain import HealthcareBlockchain

bc = HealthcareBlockchain()

bc.add_patient_record({
    "patient_id": "P001",
    "hospital": "Apollo",
    "country": "India",
    "data": "Fever Treatment"
})

bc.add_patient_record({
    "patient_id": "P001",
    "hospital": "Fortis",
    "country": "India",
    "data": "Blood Test"
})

print(bc.is_chain_valid())
print(bc.get_patient_history("P001"))
