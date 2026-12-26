


# Healthcare Fabric integration tests require a separately configured
# multi-organization test network. Never write test records to the
# persistent two-organization recovery ledger during the normal suite.
def pytest_collection_modifyitems(config, items):
    import os
    import pytest

    enabled = os.environ.get("HEALTHCARE_FABRIC_INTEGRATION", "").lower() == "true"
    protected = {
        "test_every_hospital_to_every_other_hospital",
        "test_no_consent_means_denied_for_every_other_hospital",
        "test_dataset_rows_between_all_hospitals",
        "test_dataset_denied_without_consent",
    }

    if enabled:
        return

    skip = pytest.mark.skip(
        reason="Live Fabric tests write PERMANENT test records to the ledger. Run them only on a throwaway network: HEALTHCARE_FABRIC_INTEGRATION=true (never on the live 7-hospital chain)"
    )

    for item in items:
        if item.name in protected:
            item.add_marker(skip)
