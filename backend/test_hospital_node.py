from hospital_node import HospitalNode

node = HospitalNode("Apollo Hospital")

# Doctor creates a record
tx_id, block = node.submit_transaction(
    user="Dr. Sharma",
    role="doctor",
    action="CREATE_RECORD",
    patient_id="P001",
    data={"diagnosis": "Fever"}
)

print("Transaction:", tx_id)

# Doctor reads records
records = node.access_data(
    user="Dr. Sharma",
    role="doctor",
    patient_id="P001"
)

print(records)

# Verify blockchain integrity
valid, msg, mismatches = node.verify_integrity()

print(valid)
print(msg)
print(mismatches)

node.print_audit_log()
