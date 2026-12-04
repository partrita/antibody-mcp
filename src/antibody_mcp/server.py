"""FastMCP entry point for antibody-mcp.

The four tools are intentionally small and return compact JSON. Every failure is converted
into an ``{"error": ...}`` envelope: an agent can read the message, refine the query and try
again without the MCP session dying.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

from pydantic import Field

from . import clients
from .abcat_bridge import annotate_sequence

INSTRUCTIONS = """\
Use this server for antibody, protein-engineering and translational research questions.

- search_pubmed for published evidence (returns PMID + DOI + URL).
- search_clinical_trials for trials, recruitment status and phases (returns NCT + URL).
- get_pdb_entry for structures and chain composition (returns PDB ID + download URLs).
- annotate_antibody for IMGT/Kabat/Chothia numbering and CDR boundaries of a V domain.

Always cite the returned URL or identifier when you report a finding. If a tool returns an
"error" field, explain the problem and retry with a narrower query when that is sensible.
"""

mcp = FastMCP("antibody-mcp", instructions=INSTRUCTIONS)


def _failure(source: str, exc: Exception) -> dict[str, Any]:
    return {"error": str(exc), "error_type": type(exc).__name__, "source": source}


@mcp.tool()
def search_pubmed(
    query: Annotated[
        str,
        Field(
            description=(
                "PubMed query, e.g. 'anti-PD-1 nanobody' or "
                "'bispecific antibody AND (HER2 OR EGFR)'. MeSH terms and field tags work."
            )
        ),
    ],
    max_results: Annotated[int, Field(ge=1, le=25, description="Records to return.")] = 5,
    years: Annotated[
        int,
        Field(ge=0, le=30, description="Only papers from the last N years. 0 = all time."),
    ] = 5,
) -> dict[str, Any]:
    """Search PubMed and return PMIDs, titles, journals, years, authors and DOIs.

    Results are relevance-sorted. Use this before commenting on what is known about an
    antibody target, format or engineering strategy.
    """
    try:
        return clients.search_pubmed(query, max_results=max_results, years=years)
    except (ValueError, clients.SourceError, Exception) as exc:  # noqa: BLE001 - reported to agent
        return _failure("pubmed", exc)


@mcp.tool()
def search_clinical_trials(
    condition: Annotated[
        str, Field(description="Disease or condition, e.g. 'ulcerative colitis'.")
    ],
    intervention: Annotated[
        str | None,
        Field(description="Drug, biologic or device name to narrow the search."),
    ] = None,
    status: Annotated[
        str | None,
        Field(
            description=(
                "Overall status filter such as RECRUITING, ACTIVE_NOT_RECRUITING, "
                "COMPLETED or TERMINATED. Comma-separate several values."
            )
        ),
    ] = None,
    max_results: Annotated[int, Field(ge=1, le=50, description="Trials to return.")] = 5,
) -> dict[str, Any]:
    """Search ClinicalTrials.gov for trials and return phase, status, sponsor and dates.

    Sorted by most recent update. Useful for competitive landscape and recruitment checks.
    """
    try:
        return clients.search_clinical_trials(
            condition,
            intervention=intervention,
            status=status,
            max_results=max_results,
        )
    except Exception as exc:  # noqa: BLE001
        return _failure("clinicaltrials.gov", exc)


@mcp.tool()
def get_pdb_entry(
    pdb_id: Annotated[str, Field(description="Four-character PDB ID, e.g. 1HZH or 5DK3.")],
    include_fasta: Annotated[
        bool,
        Field(description="Also return the entry's FASTA sequences (can be large)."),
    ] = False,
) -> dict[str, Any]:
    """Fetch a PDB entry summary: title, method, resolution, polymer entities and files.

    Use it to confirm that a structure exists, what chains it contains, and where to download
    coordinates. Coordinates themselves are returned as URLs, not inline.
    """
    try:
        return clients.get_pdb_entry(pdb_id, include_fasta=include_fasta)
    except Exception as exc:  # noqa: BLE001
        return _failure("rcsb-pdb", exc)


@mcp.tool()
def annotate_antibody(
    sequence: Annotated[
        str,
        Field(description="Amino-acid sequence of a VH, VK or VL domain. FASTA headers allowed."),
    ],
    scheme: Annotated[
        Literal["imgt", "kabat", "chothia", "martin", "aho"],
        Field(description="Numbering scheme to apply."),
    ] = "imgt",
) -> dict[str, Any]:
    """Number an antibody V domain and return chain type, CDR and framework boundaries.

    Requires the optional 'abcat' extra (Python 3.14+). Without it, the response explains how
    to install numbering support instead of failing.
    """
    try:
        return annotate_sequence(sequence, scheme=scheme)
    except Exception as exc:  # noqa: BLE001
        return _failure("abcat", exc)


def main() -> None:
    """Run the server over stdio (the transport MCP clients launch)."""
    mcp.run()


if __name__ == "__main__":
    main()
