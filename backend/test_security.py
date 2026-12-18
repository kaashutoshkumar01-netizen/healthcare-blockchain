from security import (
    generate_patient_key,
    encrypt_record,
    decrypt_record,
    sha256_hash,
    simulate_consent_check
)

key = generate_patient_key()

record = "Patient has diabetes"

encrypted = encrypt_record(key, record)
print("Encrypted:", encrypted)

decrypted = decrypt_record(key, encrypted)
print("Decrypted:", decrypted)

print("Hash:", sha256_hash(record))

approved = ["Apollo Hospital", "Mayo Clinic"]

print(
    "Consent:",
    simulate_consent_check("Apollo Hospital", approved)
)
