"""
dataset_generator.py
-----------------------
Generates synthetic, realistically-shaped patient records at scale.

This is NOT real patient data (using real PHI without an IRB-approved data
use agreement would be both unethical and illegal for a student project).
It is randomly generated data with the same shape and statistical variety
real EHR data has, so the system can be tested at realistic volume
(1,000 / 100,000 records) rather than a handful of toy examples.
"""

import random

FIRST_NAMES = ["Aarav", "Vivaan", "Aditya", "Ananya", "Diya", "Ishaan", "Kavya", "Meera",
               "Rohan", "Saanvi", "James", "Emma", "Liam", "Olivia", "Noah", "Ava",
               "Wei", "Fatima", "Hana", "Carlos", "Sofia", "Lucas", "Mia", "Ethan"]
LAST_NAMES = ["Sharma", "Kulkarni", "Patel", "Reddy", "Iyer", "Singh", "Gupta", "Nair",
              "Smith", "Johnson", "Garcia", "Müller", "Chen", "Kim", "Tanaka", "Silva"]
BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
ALLERGIES_POOL = ["Penicillin", "Peanuts", "Latex", "Sulfa drugs", "Aspirin", "Shellfish", "None"]
CONDITIONS_POOL = ["Hypertension", "Type 2 Diabetes", "Asthma", "Coronary Artery Disease",
                    "Hypothyroidism", "Chronic Kidney Disease", "None"]
MEDICATIONS_POOL = ["Metformin", "Amlodipine", "Atorvastatin", "Levothyroxine",
                     "Salbutamol Inhaler", "Losartan", "None"]
COUNTRIES = ["Country A", "Country B", "Country C"]
HOSPITALS = ["General Hospital", "St. Mary's Medical Center", "City Care Hospital",
             "Riverside Clinic", "National Health Institute"]


def _weighted_pick(pool, none_weight=0.4):
    """Most people don't have every allergy/condition -- bias toward 'None'."""
    if random.random() < none_weight:
        return "None"
    return random.choice([x for x in pool if x != "None"])


def generate_patient(index):
    return {
        "patient_id": f"P{index:07d}",
        "name": f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}",
        "age": random.randint(1, 95),
        "blood_type": random.choice(BLOOD_TYPES),
        "allergies": _weighted_pick(ALLERGIES_POOL, none_weight=0.55),
        "chronic_conditions": _weighted_pick(CONDITIONS_POOL, none_weight=0.5),
        "current_medications": _weighted_pick(MEDICATIONS_POOL, none_weight=0.5),
        "home_country": random.choice(COUNTRIES),
        "home_hospital": random.choice(HOSPITALS),
    }


def generate_dataset(n):
    """Generate n synthetic patient records. Fast enough for n=100,000."""
    return [generate_patient(i) for i in range(1, n + 1)]

if __name__ == "__main__":
    import json
    import time

    for n in (1_000, 100_000):
        start = time.time()
        data = generate_dataset(n)
        elapsed = time.time() - start
        print(f"Generated {n:,} synthetic patient records in {elapsed:.3f}s")
        print(f"  Sample record: {json.dumps(data[0], indent=2)}")
