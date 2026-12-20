"""SecClient state outside the network path: where it writes, atomic cache writes, the manifest case id
(SPEC-000 2.3, 3.4, 3.5)."""

import json
import os

import pytest

from app.pipeline import sec_client
from app.pipeline.fetch_filings import _rc
from app.pipeline.sec_client import OfflineMiss, SecClient, write_atomic


def test_sec_client_writes_only_under_its_own_directories(tmp_path):
    client = SecClient(offline=True, case_id="T1", raw_dir=tmp_path / "raw", results_dir=tmp_path / "res")
    with pytest.raises(OfflineMiss):
        client.get("https://www.sec.gov/Archives/edgar/data/1/x.htm")
    log = (tmp_path / "res" / "fetch_log.jsonl").read_text(encoding="utf-8")
    assert json.loads(log)["cache"] == "miss-offline"


def test_atomic_write_replaces_the_file(tmp_path):
    p = tmp_path / "index.json"
    p.write_text("old", encoding="utf-8")
    write_atomic(p, "new")
    assert p.read_text(encoding="utf-8") == "new"
    assert os.listdir(tmp_path) == ["index.json"]


def test_atomic_write_keeps_the_old_file_when_the_write_fails(tmp_path, monkeypatch):
    p = tmp_path / "index.json"
    p.write_text("old", encoding="utf-8")

    def broken_replace(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(sec_client.os, "replace", broken_replace)
    with pytest.raises(OSError):
        write_atomic(p, "new")
    assert p.read_text(encoding="utf-8") == "old"
    assert os.listdir(tmp_path) == ["index.json"]  # no temporary file left behind


def test_manifest_case_id_is_the_run_case(tmp_path):
    client = SecClient(
        offline=True, case_id="P01", run_case="P01_FILED", raw_dir=tmp_path / "raw", results_dir=tmp_path
    )
    assert _rc(client, "P01") == "P01_FILED"


def test_manifest_case_id_falls_back_to_case_id(tmp_path):
    client = SecClient(offline=True, case_id="P01", raw_dir=tmp_path / "raw", results_dir=tmp_path)
    assert client.run_case is None
    assert _rc(client, "P01") == "P01"
