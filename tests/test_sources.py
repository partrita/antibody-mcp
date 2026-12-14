"""Source-level tests: parameter building and field mapping, without touching the network.

These pin the three things the first release got wrong or left out: the clinical
trials phase/study-type filters and total count, and the RCSB deposit vs release
date mapping that made 5DK3 look deposited on its public release day.
"""

from __future__ import annotations

import sys

import pytest

from antibody_mcp import abcat_bridge, clients

# --------------------------------------------------------------- ClinicalTrials.gov


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("PHASE2", ["PHASE2"]),
        ("2", ["PHASE2"]),
        ("phase 3", ["PHASE3"]),
        ("PHASE2,PHASE3", ["PHASE2", "PHASE3"]),
        ("2, 3, 2", ["PHASE2", "PHASE3"]),
        ("early_phase1", ["EARLY_PHASE1"]),
        ("n/a", ["NA"]),
        ("", []),
        (None, []),
    ],
)
def test_normalize_phases(raw: str | None, expected: list[str]) -> None:
    assert clients.normalize_phases(raw) == expected


def test_normalize_phases_rejects_unknown_value() -> None:
    with pytest.raises(ValueError, match="unknown phase"):
        clients.normalize_phases("phase 9")


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, None),
        ("", None),
        ("any", None),
        ("interventional", "INTERVENTIONAL"),
        ("Observational", "OBSERVATIONAL"),
        ("expanded access", "EXPANDED_ACCESS"),
    ],
)
def test_normalize_study_type(raw: str | None, expected: str | None) -> None:
    assert clients.normalize_study_type(raw) == expected


def test_normalize_study_type_rejects_unknown_value() -> None:
    with pytest.raises(ValueError, match="unknown study type"):
        clients.normalize_study_type("case study")


def test_ctgov_filter_builds_area_expression() -> None:
    assert clients.ctgov_filter(None, ["PHASE2"]) == "AREA[Phase]PHASE2"
    assert (
        clients.ctgov_filter("INTERVENTIONAL", ["PHASE2"])
        == "AREA[StudyType]INTERVENTIONAL AND AREA[Phase]PHASE2"
    )
    assert (
        clients.ctgov_filter("INTERVENTIONAL", ["PHASE2", "PHASE3"])
        == "AREA[StudyType]INTERVENTIONAL AND AREA[Phase](PHASE2 OR PHASE3)"
    )
    assert clients.ctgov_filter("INTERVENTIONAL", []) == "AREA[StudyType]INTERVENTIONAL"
    assert clients.ctgov_filter(None, []) is None


def _study_payload() -> dict:
    return {
        "totalCount": 42,
        "studies": [
            {
                "protocolSection": {
                    "identificationModule": {"nctId": "NCT00000001", "briefTitle": "A trial"},
                    "statusModule": {"overallStatus": "RECRUITING"},
                    "designModule": {"phases": ["PHASE2"], "studyType": "INTERVENTIONAL"},
                }
            }
        ],
    }


def test_search_clinical_trials_sends_phase_study_type_and_total_count(monkeypatch) -> None:
    captured: dict = {}

    def fake_get_json(url: str, params: dict | None = None) -> dict:
        captured["url"] = url
        captured["params"] = params
        return _study_payload()

    monkeypatch.setattr(clients, "_get_json", fake_get_json)

    result = clients.search_clinical_trials(
        "ulcerative colitis",
        intervention="adalimumab",
        status="recruiting, completed",
        phase="PHASE2,PHASE3",
        max_results=1,
    )

    params = captured["params"]
    assert captured["url"].endswith("/studies")
    assert params["query.cond"] == "ulcerative colitis"
    assert params["query.intr"] == "adalimumab"
    assert params["filter.overallStatus"] == "RECRUITING,COMPLETED"
    assert (
        params["filter.advanced"]
        == "AREA[StudyType]INTERVENTIONAL AND AREA[Phase](PHASE2 OR PHASE3)"
    )
    assert params["countTotal"] == "true"

    assert result["total_count"] == 42
    assert result["count"] == 1
    assert result["phases"] == ["PHASE2", "PHASE3"]
    assert result["study_type"] == "INTERVENTIONAL"
    assert result["results"][0]["nct_id"] == "NCT00000001"
    assert result["results"][0]["url"] == "https://clinicaltrials.gov/study/NCT00000001"


def test_search_clinical_trials_can_drop_the_type_filter(monkeypatch) -> None:
    captured: dict = {}

    def fake_get_json(url: str, params: dict | None = None) -> dict:
        captured["params"] = params
        return {"totalCount": 1, "studies": []}

    monkeypatch.setattr(clients, "_get_json", fake_get_json)

    result = clients.search_clinical_trials("ulcerative colitis", study_type="any")

    assert "filter.advanced" not in captured["params"]
    assert result["study_type"] is None
    assert result["phases"] is None
    assert result["total_count"] == 1


def test_search_clinical_trials_reports_bad_phase_without_requesting(monkeypatch) -> None:
    def fake_get_json(url: str, params: dict | None = None) -> dict:  # pragma: no cover
        raise AssertionError("no request should be made for an invalid phase")

    monkeypatch.setattr(clients, "_get_json", fake_get_json)

    with pytest.raises(ValueError, match="unknown phase"):
        clients.search_clinical_trials("ulcerative colitis", phase="phase 9")


# ------------------------------------------------------------------------ RCSB PDB


def test_get_pdb_entry_separates_deposit_and_release_dates(monkeypatch) -> None:
    entry = {
        "rcsb_accession_info": {
            "deposit_date": "2015-09-02T00:00:00.000+00:00",
            "initial_release_date": "2015-11-18T00:00:00.000+00:00",
        },
        "struct": {"title": "Crystal Structure of Pembrolizumab"},
        "rcsb_entry_info": {"resolution_combined": [2.28], "polymer_entity_count": 0},
        "rcsb_entry_container_identifiers": {"polymer_entity_ids": []},
        "exptl": [{"method": "X-RAY DIFFRACTION"}],
    }
    monkeypatch.setattr(clients, "_get_json", lambda url, params=None: entry)

    record = clients.get_pdb_entry("5dk3")

    assert record["pdb_id"] == "5DK3"
    assert record["deposit_date"].startswith("2015-09-02")
    assert record["released"].startswith("2015-11-18")
    # The old field name carried the release date and was read as the deposit date.
    assert "deposited" not in record


# ------------------------------------------------------------------ numbering hint


def test_numbering_error_shows_real_import_error_and_uvx_fix() -> None:
    exc = ModuleNotFoundError("No module named 'abcat'", name="abcat")

    payload = abcat_bridge._numbering_unavailable(exc, residue_count=31)

    assert "No module named 'abcat'" in payload["import_error"]
    assert payload["import_error"].startswith("ModuleNotFoundError")
    assert payload["fix"]["claude_desktop_config"]["mcpServers"]["antibody"]["args"] == [
        "--python",
        "3.14",
        "--from",
        "antibody-mcp[numbering]",
        "antibody-mcp",
    ]
    assert 'uvx --python 3.14 --from "antibody-mcp[numbering]" antibody-mcp' in payload[
        "fix"
    ]["claude_code"]
    assert "throwaway environment" in payload["fix"]["why"]
    assert payload["sequence_length"] == 31


def test_numbering_error_covers_import_time_failure(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "abcat", None)  # makes `from abcat import ...` raise

    payload = abcat_bridge.annotate_sequence("EVQLVESGGGLVQPGGSLRLSCAASGFTFS")

    assert "error" in payload
    assert payload["import_error"]
    assert payload["fix"]["claude_desktop_config"]["mcpServers"]["antibody"]["args"][:2] == [
        "--python",
        "3.14",
    ]
