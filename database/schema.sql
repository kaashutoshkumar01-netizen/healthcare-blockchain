CREATE TABLE patients(
    patient_id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    age INT,
    gender VARCHAR(20),
    blood_group VARCHAR(10),
    phone VARCHAR(20)
);

CREATE TABLE doctors(
    doctor_id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    specialization VARCHAR(100)
);

CREATE TABLE medical_records(
    record_id SERIAL PRIMARY KEY,
    patient_id INT,
    diagnosis TEXT,
    prescription TEXT,
    report_hash TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE audit_logs(
    log_id SERIAL PRIMARY KEY,
    user_name VARCHAR(100),
    action VARCHAR(200),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
