"""
federated.py
-------------
A minimal simulation of federated learning across hospitals: each hospital
trains a tiny local model on its own private data (never shared), and only
the resulting model WEIGHTS are sent to be aggregated into one global model.

This stands in for a real federated learning framework (e.g. Flower, TensorFlow
Federated) -- the point being demonstrated is architectural: raw patient data
never leaves the hospital, only numeric model updates do.
"""

import random


def local_train(hospital_name, local_data_size, seed):
    """Simulates a hospital training a tiny local model on its own patients.
    Returns model weights only -- never the underlying patient data."""
    random.seed(seed)
    # Pretend model: 4 weights, nudged toward some "true" pattern based on
    # how much local data this hospital has (more data -> more confident weights).
    base = [0.42, -0.17, 0.63, 0.05]
    noise_scale = 1.0 / max(local_data_size, 1)
    weights = [round(w + random.uniform(-noise_scale, noise_scale), 4) for w in base]
    print(f"  '{hospital_name}' trained locally on {local_data_size} records (data never leaves the hospital)")
    print(f"    -> local weights sent for aggregation: {weights}")
    return weights


def federated_average(weight_sets):
    """Aggregates weights from multiple hospitals into one global model,
    without ever seeing any hospital's raw patient data."""
    n = len(weight_sets)
    dims = len(weight_sets[0])
    averaged = [round(sum(w[d] for w in weight_sets) / n, 4) for d in range(dims)]
    return averaged
