"""Live checks against the real public APIs.

Skipped unless ``ANTIBODY_MCP_LIVE=1`` so CI stays offline and fast. Run them
before a release:

    ANTIBODY_MCP_LIVE=1 uv run pytest tests/test_live.py -q
"""

from __future__ import annotations

import os

import pytest

from antibody_mcp import clients

pytestmark = pytest.mark.skipif(
    os.getenv("ANTIBODY_MCP_LIVE") != "1",
    reason="live network test; set ANTIBODY_MCP_LIVE=1 to run it",
)


def test_pdb_5dk3_reports_deposit_date_not_release_date() -> None:
    entry = clients.get_pdb_entry("5DK3")

    assert entry["deposit_date"].startswith("2015-09-02")
    assert entry["released"].startswith("2015-11-18")
    assert entry["polymer_entity_count"] == 2


def test_trials_phase_filter_and_total_count() -> None:
    result = clients.search_clinical_trials("ulcerative colitis", phase="PHASE3", max_results=3)

    assert isinstance(result["total_count"], int)
    assert result["total_count"] > 0
    assert result["phases"] == ["PHASE3"]
    for record in result["results"]:
        assert "PHASE3" in record["phase"]
        assert record["study_type"] == "INTERVENTIONAL"


def test_pubmed_example_query_returns_citable_records() -> None:
    result = clients.search_pubmed("anti-PD-1 nanobody", max_results=2, years=5)

    assert result["count"] == 2
    for record in result["results"]:
        assert record["pmid"].isdigit()
        assert record["doi"]
        assert record["url"].startswith("https://pubmed.ncbi.nlm.nih.gov/")
