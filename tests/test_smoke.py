"""Smoke tests: the server starts, exposes four tools, and input handling is sane.

No network access is used here — these tests must pass in CI without hitting PubMed,
ClinicalTrials.gov or RCSB.
"""

from __future__ import annotations

import asyncio

import pytest

from antibody_mcp import clients
from antibody_mcp.abcat_bridge import annotate_sequence, clean_sequence
from antibody_mcp.server import mcp

EXPECTED_TOOLS = {
    "search_pubmed",
    "search_clinical_trials",
    "get_pdb_entry",
    "annotate_antibody",
}


def test_server_exposes_four_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    assert {tool.name for tool in tools} == EXPECTED_TOOLS
    for tool in tools:
        assert tool.description, f"{tool.name} has no description"


def test_pubmed_term_adds_date_window() -> None:
    term = clients.pubmed_term("anti-PD-1 nanobody", years=5)
    assert term.startswith("(anti-PD-1 nanobody)")
    assert "[dp]" in term


def test_pubmed_term_without_window() -> None:
    assert clients.pubmed_term("  bispecific   antibody ", years=0) == "bispecific antibody"


def test_pubmed_term_rejects_empty() -> None:
    with pytest.raises(ValueError):
        clients.pubmed_term("   ")


def test_pubmed_records_are_compact() -> None:
    summary = {
        "result": {
            "uids": ["39000001"],
            "39000001": {
                "title": "A test antibody paper.",
                "fulljournalname": "mAbs",
                "pubdate": "2024 Mar-Apr",
                "authors": [
                    {"name": "Kim T", "authtype": "Author"},
                    {"name": "Lee J", "authtype": "Author"},
                    {"name": "Park S", "authtype": "Author"},
                    {"name": "Choi H", "authtype": "Author"},
                ],
                "articleids": [
                    {"idtype": "pubmed", "value": "39000001"},
                    {"idtype": "doi", "value": "10.1000/test"},
                ],
            },
        }
    }
    records = clients._pubmed_records(summary, max_results=5)
    assert records[0]["pmid"] == "39000001"
    assert records[0]["year"] == "2024"
    assert records[0]["doi"] == "10.1000/test"
    assert records[0]["author_count"] == 4
    assert len(records[0]["authors"]) == 3


@pytest.mark.parametrize("raw,expected", [("5dk3", "5DK3"), (" 1hzh ", "1HZH")])
def test_normalize_pdb_id(raw: str, expected: str) -> None:
    assert clients.normalize_pdb_id(raw) == expected


def test_normalize_pdb_id_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        clients.normalize_pdb_id("P12345")


def test_clean_sequence_handles_fasta() -> None:
    fasta = ">sp|test\nEVQLVES GGG\nLVQPGG\n"
    assert clean_sequence(fasta) == "EVQLVESGGGLVQPGG"


def test_clean_sequence_rejects_invalid_residues() -> None:
    with pytest.raises(ValueError):
        clean_sequence("EVQLVES#")


def test_annotate_without_abcat_or_with_it() -> None:
    result = annotate_sequence("EVQLVESGGGLVQPGGSLRLSCAASGFTFS", scheme="imgt")
    # Either numbering ran or the response explains how to enable it; never a crash.
    assert "error" in result or "analysis" in result
