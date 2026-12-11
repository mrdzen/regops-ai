"""SPEC-000 2.3: manifest rows carry the run's own case id, declared on SecClient."""

from app.pipeline.fetch_filings import _rc
from app.pipeline.sec_client import SecClient


def test_manifest_case_id_is_the_run_case():
    client = SecClient(offline=True, case_id="P01", run_case="P01_FILED")
    assert _rc(client, "P01") == "P01_FILED"


def test_manifest_case_id_falls_back_to_case_id():
    client = SecClient(offline=True, case_id="P01")
    assert client.run_case is None
    assert _rc(client, "P01") == "P01"
