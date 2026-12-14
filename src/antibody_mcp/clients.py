"""Thin, dependency-light HTTP clients for the public sources behind antibody-mcp.

Each function returns plain JSON-serialisable data so the MCP layer can hand it to an
agent without further conversion. Network and parsing errors are raised as
``SourceError`` and turned into an ``{"error": ...}`` envelope by ``server.py``.
"""

from __future__ import annotations

import os
import re
from datetime import date
from typing import Any

import httpx

NCBI_EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CTGOV_API = "https://clinicaltrials.gov/api/v2/studies"
RCSB_ENTRY = "https://data.rcsb.org/rest/v1/core/entry"
RCSB_ENTITY = "https://data.rcsb.org/rest/v1/core/polymer_entity"
RCSB_FILES = "https://files.rcsb.org/download"
RCSB_FASTA = "https://www.rcsb.org/fasta/entry"

USER_AGENT = "antibody-mcp/0.1 (+https://github.com/partrita/antibody-mcp)"
_PDB_ID = re.compile(r"^[0-9][A-Za-z0-9]{3}$")
_YEAR = re.compile(r"(19|20)\d{2}")


class SourceError(RuntimeError):
    """A public data source was unreachable or returned an unusable payload."""


def _timeout() -> float:
    try:
        return float(os.getenv("ANTIBODY_MCP_TIMEOUT", "20"))
    except ValueError:
        return 20.0


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=_timeout(),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    )


def _get_json(url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        with _client() as client:
            response = client.get(url, params=params)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        raise SourceError(f"{url}: {exc}") from exc
    except ValueError as exc:  # non-JSON body
        raise SourceError(f"{url}: response was not JSON") from exc
    if not isinstance(payload, dict):
        raise SourceError(f"{url}: unexpected payload type {type(payload).__name__}")
    return payload


def _dig(payload: Any, *path: str, default: Any = None) -> Any:
    """Read a nested dict path without a chain of ``if`` statements."""
    current = payload
    for key in path:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


# --------------------------------------------------------------------------- PubMed


def pubmed_term(query: str, years: int = 5) -> str:
    """Add a publication-date window to a PubMed query.

    ``years=0`` searches all time. The upper bound is deliberately far in the
    future so records with electronic publication dates are not dropped.
    """
    clean = " ".join(query.split())
    if not clean:
        raise ValueError("query must not be empty")
    if years and years > 0:
        first_year = date.today().year - years + 1
        return f"({clean}) AND ({first_year}:3000[dp])"
    return clean


def _pubmed_params() -> dict[str, str]:
    params = {"tool": "antibody-mcp"}
    if email := os.getenv("NCBI_EMAIL"):
        params["email"] = email
    if api_key := os.getenv("NCBI_API_KEY"):
        params["api_key"] = api_key
    return params


def _pubmed_records(summary: dict[str, Any], max_results: int) -> list[dict[str, Any]]:
    result = summary.get("result", {})
    records: list[dict[str, Any]] = []
    for uid in result.get("uids", [])[:max_results]:
        item = result.get(uid, {})
        identifiers = item.get("articleids", []) or []
        doi = next(
            (entry.get("value") for entry in identifiers if entry.get("idtype") == "doi"),
            None,
        )
        authors = [
            entry.get("name")
            for entry in item.get("authors", []) or []
            if entry.get("authtype") == "Author" and entry.get("name")
        ]
        published = str(item.get("pubdate") or item.get("sortpubdate") or "")
        year_match = _YEAR.search(published)
        records.append(
            {
                "pmid": str(uid),
                "title": (item.get("title") or "").rstrip("."),
                "journal": item.get("fulljournalname") or item.get("source"),
                "year": year_match.group(0) if year_match else None,
                "authors": authors[:3],
                "author_count": len(authors),
                "doi": doi,
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
            }
        )
    return records


def search_pubmed(query: str, max_results: int = 5, years: int = 5) -> dict[str, Any]:
    term = pubmed_term(query, years)
    search = _get_json(
        f"{NCBI_EUTILS}/esearch.fcgi",
        {
            "db": "pubmed",
            "term": term,
            "retmode": "json",
            "retmax": str(max_results),
            "sort": "relevance",
            **_pubmed_params(),
        },
    )
    ids = _dig(search, "esearchresult", "idlist", default=[])
    if not ids:
        return {"query": query, "term": term, "count": 0, "results": []}
    summary = _get_json(
        f"{NCBI_EUTILS}/esummary.fcgi",
        {
            "db": "pubmed",
            "id": ",".join(ids),
            "retmode": "json",
            **_pubmed_params(),
        },
    )
    records = _pubmed_records(summary, max_results)
    return {"query": query, "term": term, "count": len(records), "results": records}


# --------------------------------------------------------------- ClinicalTrials.gov

# Phase and study-type values ClinicalTrials.gov accepts in its filter language.
CTGOV_PHASES = ("EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA")
CTGOV_STUDY_TYPES = ("INTERVENTIONAL", "OBSERVATIONAL", "EXPANDED_ACCESS")

_PHASE_ALIASES = {
    "EARLYPHASE1": "EARLY_PHASE1",
    "EARLY1": "EARLY_PHASE1",
    "PHASE1": "PHASE1",
    "1": "PHASE1",
    "PHASE2": "PHASE2",
    "2": "PHASE2",
    "PHASE3": "PHASE3",
    "3": "PHASE3",
    "PHASE4": "PHASE4",
    "4": "PHASE4",
    "NA": "NA",
    "NOTAPPLICABLE": "NA",
}

_STUDY_TYPE_ALIASES: dict[str, str | None] = {
    "ANY": None,
    "ALL": None,
    "BOTH": None,
    "INTERVENTIONAL": "INTERVENTIONAL",
    "INT": "INTERVENTIONAL",
    "TRIAL": "INTERVENTIONAL",
    "OBSERVATIONAL": "OBSERVATIONAL",
    "OBS": "OBSERVATIONAL",
    "EXPANDEDACCESS": "EXPANDED_ACCESS",
    "EXPANDED": "EXPANDED_ACCESS",
}


def _squash(value: str) -> str:
    """Upper-case a user token and drop the separators people sprinkle into it."""
    return re.sub(r"[\s_\-/]", "", value).upper()


def normalize_phases(phase: str | None) -> list[str]:
    """Turn a phase request into ClinicalTrials.gov phase codes.

    Accepts the API spelling (``PHASE2``), the short form (``2``), a friendly
    ``phase 2`` and comma-separated combinations such as ``PHASE2,PHASE3``.
    """
    if not phase or not phase.strip():
        return []
    codes: list[str] = []
    for token in re.split(r"[,;]", phase):
        key = _squash(token)
        if not key:
            continue
        if key not in _PHASE_ALIASES:
            raise ValueError(
                f"unknown phase '{token.strip()}'; use one of {', '.join(CTGOV_PHASES)} "
                "(2 or 'phase 2' also work)"
            )
        code = _PHASE_ALIASES[key]
        if code not in codes:
            codes.append(code)
    return codes


def normalize_study_type(study_type: str | None) -> str | None:
    """Map a study-type request to an API code; ``None`` means no type filter."""
    if not study_type or not study_type.strip():
        return None
    key = _squash(study_type)
    if key not in _STUDY_TYPE_ALIASES:
        raise ValueError(
            f"unknown study type '{study_type.strip()}'; use one of "
            f"{', '.join(CTGOV_STUDY_TYPES)} or ANY"
        )
    return _STUDY_TYPE_ALIASES[key]


def ctgov_filter(study_type: str | None, phases: list[str]) -> str | None:
    """Build an ``AREA[...]`` expression for ``filter.advanced``.

    ``filter.advanced`` is the one API v2 parameter that combines several
    values with OR, which ``aggFilters`` cannot do (it accepts a single value
    per filter name).
    """
    clauses: list[str] = []
    if study_type:
        clauses.append(f"AREA[StudyType]{study_type}")
    if len(phases) == 1:
        clauses.append(f"AREA[Phase]{phases[0]}")
    elif phases:
        clauses.append("AREA[Phase](" + " OR ".join(phases) + ")")
    return " AND ".join(clauses) or None


def _status_filter(status: str | None) -> str | None:
    """Normalise one or more overall-status values into the comma-separated form."""
    if not status or not status.strip():
        return None
    values = [
        _squash(value)
        for value in re.split(r"[,;]", status)
        if value.strip()
    ]
    return ",".join(values) or None


def search_clinical_trials(
    condition: str,
    intervention: str | None = None,
    status: str | None = None,
    phase: str | None = None,
    study_type: str | None = "INTERVENTIONAL",
    max_results: int = 5,
) -> dict[str, Any]:
    """Search ClinicalTrials.gov (API v2) by condition, intervention, status and phase.

    Interventional trials are the default; pass ``study_type="any"`` to include
    observational records. ``total_count`` is the number of matching studies on
    the server, so it is larger than ``count`` (the records returned here).
    """
    if not condition.strip():
        raise ValueError("condition must not be empty")
    phases = normalize_phases(phase)
    type_code = normalize_study_type(study_type)
    status_code = _status_filter(status)

    params: dict[str, Any] = {
        "query.cond": condition.strip(),
        "pageSize": max(1, min(max_results, 50)),
        "sort": "LastUpdatePostDate:desc",
        "countTotal": "true",
    }
    if intervention and intervention.strip():
        params["query.intr"] = intervention.strip()
    if status_code:
        params["filter.overallStatus"] = status_code
    if advanced := ctgov_filter(type_code, phases):
        params["filter.advanced"] = advanced

    payload = _get_json(CTGOV_API, params)
    studies = payload.get("studies", []) or []
    records = []
    for study in studies[:max_results]:
        protocol = study.get("protocolSection", {})
        identification = protocol.get("identificationModule", {})
        status_module = protocol.get("statusModule", {})
        design = protocol.get("designModule", {})
        records.append(
            {
                "nct_id": identification.get("nctId"),
                "title": identification.get("briefTitle") or identification.get("officialTitle"),
                "status": status_module.get("overallStatus"),
                "phase": design.get("phases", []),
                "study_type": design.get("studyType"),
                "conditions": _dig(protocol, "conditionsModule", "conditions", default=[]),
                "interventions": [
                    item.get("name")
                    for item in _dig(
                        protocol, "armsInterventionsModule", "interventions", default=[]
                    )
                    if isinstance(item, dict)
                ],
                "sponsor": _dig(
                    protocol, "sponsorCollaboratorsModule", "leadSponsor", "name"
                ),
                "start_date": _dig(status_module, "startDateStruct", "date"),
                "primary_completion": _dig(
                    status_module, "primaryCompletionDateStruct", "date"
                ),
                "has_results": study.get("hasResults", False),
                "url": f"https://clinicaltrials.gov/study/{identification.get('nctId')}",
            }
        )
    return {
        "condition": condition,
        "intervention": intervention,
        "status": status_code,
        "phases": phases or None,
        "study_type": type_code,
        "total_count": payload.get("totalCount"),
        "count": len(records),
        "results": records,
    }


# ------------------------------------------------------------------------ RCSB PDB


def normalize_pdb_id(pdb_id: str) -> str:
    clean = pdb_id.strip().upper()
    if not _PDB_ID.match(clean):
        raise ValueError(
            f"'{pdb_id}' is not a PDB ID (expected 4 characters such as 1HZH or 5DK3)"
        )
    return clean


def _entity_summaries(pdb_id: str) -> list[dict[str, Any]]:
    entry = _get_json(f"{RCSB_ENTRY}/{pdb_id}")
    entity_ids = _dig(
        entry, "rcsb_entry_container_identifiers", "polymer_entity_ids", default=[]
    ) or []
    summaries = []
    for entity_id in entity_ids[:8]:
        try:
            entity = _get_json(f"{RCSB_ENTITY}/{pdb_id}/{entity_id}")
        except SourceError:
            continue
        summaries.append(
            {
                "entity_id": str(entity_id),
                "description": _dig(entity, "rcsb_polymer_entity", "pdbx_description"),
                "type": _dig(entity, "entity_poly", "type"),
                "length": _dig(entity, "entity_poly", "rcsb_sample_sequence_length"),
            }
        )
    return summaries


def get_pdb_entry(pdb_id: str, include_fasta: bool = False) -> dict[str, Any]:
    clean = normalize_pdb_id(pdb_id)
    entry = _get_json(f"{RCSB_ENTRY}/{clean}")
    resolutions = _dig(entry, "rcsb_entry_info", "resolution_combined", default=[]) or []
    record: dict[str, Any] = {
        "pdb_id": clean,
        "title": _dig(entry, "struct", "title"),
        "method": next(
            (item.get("method") for item in entry.get("exptl", []) if item.get("method")),
            None,
        ),
        "resolution_angstrom": resolutions[0] if resolutions else None,
        # PDB has two different dates and people quote them for priority claims:
        # deposit_date is when the coordinates arrived, initial_release_date is
        # when they became public (5DK3: 2015-09-02 vs 2015-11-18).
        "deposit_date": _dig(entry, "rcsb_accession_info", "deposit_date"),
        "released": _dig(entry, "rcsb_accession_info", "initial_release_date"),
        "keywords": _dig(entry, "struct_keywords", "pdbx_keywords"),
        "polymer_entity_count": _dig(entry, "rcsb_entry_info", "polymer_entity_count"),
        "polymer_entities": _entity_summaries(clean),
        "download_url": {
            "pdb": f"{RCSB_FILES}/{clean}.pdb",
            "cif": f"{RCSB_FILES}/{clean}.cif",
        },
        "url": f"https://www.rcsb.org/structure/{clean}",
    }
    if include_fasta:
        try:
            with _client() as client:
                response = client.get(f"{RCSB_FASTA}/{clean}")
                response.raise_for_status()
                record["fasta"] = response.text[:20_000]
        except httpx.HTTPError as exc:
            record["fasta_error"] = str(exc)
    return record
