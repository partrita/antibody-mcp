# antibody-mcp

**An MCP server for antibody and biologics research — PubMed, ClinicalTrials.gov, RCSB PDB and antibody numbering in one tool call.**

[![PyPI](https://img.shields.io/pypi/v/antibody-mcp)](https://pypi.org/project/antibody-mcp/)
[![CI](https://github.com/partrita/antibody-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/partrita/antibody-mcp/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-compatible-6f42c1)](https://modelcontextprotocol.io)

> **Python 3.10+ for the server, 3.14+ for antibody numbering.** `abcat`, the numbering
> engine behind `annotate_antibody`, requires Python 3.14; the PubMed, trials and PDB tools
> run on 3.10+. Skip to [Numbering needs Python 3.14](#numbering-needs-python-314) before
> pasting a config if you want all four tools.

Give Claude Desktop, Claude Code, Cursor or any MCP-compatible agent the four things an
antibody engineer looks up every day: **what has been published**, **what is in the clinic**,
**what the structure looks like**, and **how the sequence numbers**.

No API keys are required. Everything is queried from free public endpoints.

---

## Why another bio MCP server?

| | Generic literature MCP | **antibody-mcp** |
| --- | --- | --- |
| PubMed search | ✅ | ✅ with date windows and DOI/PMID |
| ClinicalTrials.gov | ⚠️ often missing | ✅ status / phase / intervention filters |
| PDB | ⚠️ raw file dump | ✅ entry summary + chain composition, coordinates on demand |
| Antibody numbering | ❌ | ✅ IMGT · Kabat · Chothia · Martin · AHo + CDR1/2/3 via [`abcat`](https://github.com/partrita/abcat) — needs Python 3.14+ and an extra install step |
| Context cost | large blobs | compact JSON, one record per hit |

The tools are designed to be **cheap in tokens and explicit about sources**: every result
carries the query, the source URL and an `error` field instead of raising, so an agent can
retry with a better query instead of losing the turn.

---

## Quick start

```bash
# Three tools: PubMed, ClinicalTrials.gov, PDB (Python 3.10+)
uvx antibody-mcp

# All four tools, including antibody numbering (Python 3.14+)
uvx --python 3.14 --from "antibody-mcp[numbering]" antibody-mcp

# or install it into a project
uv add antibody-mcp
```

### Numbering needs Python 3.14

`annotate_antibody` is the tool the other servers do not have, and it is the only part that
needs Python 3.14: `abcat` (and the ANARCI stack under it) declares `requires-python >= 3.14`,
the rest of the server runs on 3.10+. Three things follow, and all three bit early users:

- `uvx antibody-mcp` gives you three tools. `annotate_antibody` then answers with the real
  import error and the exact launcher change, instead of a generic "install abcat"
  suggestion that cannot work.
- **The launch command is what installs numbering.** `uvx` runs the server from a throwaway
  environment, so `pip install abcat` or `uv add "antibody-mcp[numbering]"` in some other
  environment never reaches the interpreter that serves your client.
- The `numbering` extra is gated with `python_version >= '3.14'`, so `uvx`, `uv sync` and
  `uv run` still start on 3.10–3.13; numbering is simply not installed there and
  `annotate_antibody` says so. To actually get it, pin the interpreter with `--python 3.14`
  (uv downloads a matching one if you do not have it).

| Client | Launcher that installs numbering |
| --- | --- |
| Claude Desktop · Cursor | `"command": "uvx"`, `"args": ["--python", "3.14", "--from", "antibody-mcp[numbering]", "antibody-mcp"]` |
| Claude Code | `claude mcp add antibody -- uvx --python 3.14 --from "antibody-mcp[numbering]" antibody-mcp` |
| Antigravity CLI | same `args` array as Claude Desktop |
| Codex CLI | `args = ["--python", "3.14", "--from", "antibody-mcp[numbering]", "antibody-mcp"]` |
| OpenCode | `"command": ["uvx", "--python", "3.14", "--from", "antibody-mcp[numbering]", "antibody-mcp"]` |

All client configs below start the three-tool server; swap in the launcher from the table
when you want numbering as well.

### Claude Desktop

`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or
`%APPDATA%\Claude\claude_desktop_config.json` (Windows):

```json
{
  "mcpServers": {
    "antibody": {
      "command": "uvx",
      "args": ["antibody-mcp"],
      "env": {
        "NCBI_EMAIL": "you@example.com",
        "NCBI_API_KEY": ""
      }
    }
  }
}
```

### Cursor

`~/.cursor/mcp.json` — same `mcpServers` block as above.

### Claude Code

```bash
claude mcp add antibody -- uvx antibody-mcp
```

### Antigravity CLI (`agy`)

`~/.gemini/config/mcp_config.json` for every project, or `.agents/mcp_config.json` inside a
workspace:

```json
{
  "mcpServers": {
    "antibody": {
      "command": "uvx",
      "args": ["antibody-mcp"],
      "env": {
        "NCBI_EMAIL": "you@example.com"
      }
    }
  }
}
```

### Codex CLI (`codex`)

`~/.codex/config.toml` (global) or `.codex/config.toml` in a project:

```toml
[mcp_servers.antibody]
command = "uvx"
args = ["antibody-mcp"]
env = { "NCBI_EMAIL" = "you@example.com" }
```

Or let the CLI write it:

```bash
codex mcp add antibody --env NCBI_EMAIL=you@example.com -- uvx antibody-mcp
```

### OpenCode CLI (`opencode`)

```bash
opencode mcp add antibody --env NCBI_EMAIL=you@example.com -- uvx antibody-mcp
```

or by hand in `~/.config/opencode/opencode.jsonc` (global) or `opencode.jsonc` in a project:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "antibody": {
        "type": "local",
        "command": ["uvx", "antibody-mcp"],
        "environment": {
          "NCBI_EMAIL": "you@example.com"
        }
      }
    }
  }
}
```

Restart the client and ask:

> *"Find recent papers on anti-PD-1 nanobodies, then show me the chain composition of PDB 5DK3."*

---

## Tools

| Tool | Arguments | What it returns | Source |
| --- | --- | --- | --- |
| `search_pubmed` | `query`, `max_results=5`, `years=5` | PMID, title, journal, year, authors, DOI, URL. Sorted by relevance. | NCBI E-utilities |
| `search_clinical_trials` | `condition`, `intervention?`, `status?`, `phase?`, `study_type="INTERVENTIONAL"`, `max_results=5` | `total_count` for the whole query plus NCT id, title, status, phase, conditions, interventions, sponsor, dates, URL | ClinicalTrials.gov API v2 |
| `get_pdb_entry` | `pdb_id`, `include_fasta=false` | Title, method, resolution, `deposit_date`, `released`, polymer entities + descriptions, download URL, optional FASTA | RCSB PDB Data API |
| `annotate_antibody` | `sequence`, `scheme="imgt"` | Chain type (VH/VK/VL), numbering scheme, CDR1/2/3 and framework sequences, isotype/subclass when a constant region is present | [`abcat`](https://github.com/partrita/abcat) (optional) |

`scheme` accepts `imgt`, `kabat`, `chothia`, `martin`, `aho`.

`phase` takes `EARLY_PHASE1`, `PHASE1`–`PHASE4` or `NA` (short `2`, or `phase 2,phase 3`, also
work). Trials are interventional by default; pass `study_type="any"` to include observational
studies. `total_count` is the number of matching studies on the server, so it is larger than
the `count` of records returned.

### Example tool output

Real output of `search_pubmed("anti-PD-1 nanobody", max_results=2, years=5)` on 2026-12-15,
unmodified:

```json
{
  "query": "anti-PD-1 nanobody",
  "term": "(anti-PD-1 nanobody) AND (2022:3000[dp])",
  "count": 2,
  "results": [
    {
      "pmid": "38031188",
      "title": "Nanobody-based trispecific T cell engager (Nb-TriTE) enhances therapeutic efficacy by overcoming tumor-mediated immunosuppression",
      "journal": "Journal of hematology & oncology",
      "year": "2023",
      "authors": [
        "Ding Z",
        "Sun S",
        "Wang X"
      ],
      "author_count": 13,
      "doi": "10.1186/s13045-023-01507-4",
      "url": "https://pubmed.ncbi.nlm.nih.gov/38031188/"
    },
    {
      "pmid": "41134065",
      "title": "Anti-PD-1 Nanobody-Armored MSLN CAR-T Therapy for Malignant Mesothelioma: Preclinical and Clinical Studies",
      "journal": "Advanced science (Weinheim, Baden-Wurttemberg, Germany)",
      "year": "2026",
      "authors": [
        "Sun Y",
        "Yang H",
        "Xu Q"
      ],
      "author_count": 24,
      "doi": "10.1002/advs.202508754",
      "url": "https://pubmed.ncbi.nlm.nih.gov/41134065/"
    }
  ]
}
```

Dates are the field to watch in `get_pdb_entry`: `deposit_date` is when the coordinates
arrived at the PDB, `released` is when they became public. They are different days, and only
one of them supports a priority claim:

```json
{
  "pdb_id": "5DK3",
  "deposit_date": "2015-09-02T00:00:00.000+00:00",
  "released": "2015-11-18T00:00:00.000+00:00"
}
```

---

## Architecture

```mermaid
flowchart LR
    A[MCP client<br/>Claude · Cursor · Code] -->|stdio / JSON-RPC| B[antibody-mcp<br/>FastMCP]
    B --> C[search_pubmed]
    B --> D[search_clinical_trials]
    B --> E[get_pdb_entry]
    B --> F[annotate_antibody]
    C --> C1[(NCBI<br/>E-utilities)]
    D --> D1[(ClinicalTrials.gov<br/>API v2)]
    E --> E1[(RCSB PDB<br/>Data API)]
    F --> F1[abcat / ANARCI<br/>optional]
```

```
src/antibody_mcp/
├── server.py        # FastMCP instance + the four @mcp.tool functions
├── clients.py       # thin, typed HTTP wrappers for the three public APIs
├── abcat_bridge.py  # optional antibody numbering via abcat
└── __main__.py      # `python -m antibody_mcp`
```

---

## Configuration

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `NCBI_EMAIL` | unset | NCBI asks for a contact address; improves rate-limit behaviour |
| `NCBI_API_KEY` | unset | Raises NCBI limit from 3 to 10 requests/second |
| `ANTIBODY_MCP_TIMEOUT` | `20` | HTTP timeout in seconds |

---

## Development

```bash
git clone https://github.com/partrita/antibody-mcp.git
cd antibody-mcp
uv sync --extra dev               # base tools; numbering is optional and needs Python 3.14+
uv run pytest -q
uv run ruff check .
uv run antibody-mcp               # starts the stdio server

# with numbering (abcat needs Python 3.14+, uv fetches an interpreter if needed)
uv run -p 3.14 --extra numbering antibody-mcp

# live checks against PubMed, ClinicalTrials.gov and RCSB (skipped by default)
ANTIBODY_MCP_LIVE=1 uv run pytest tests/test_live.py -q
```

Inspect the server interactively:

```bash
npx @modelcontextprotocol/inspector uv run antibody-mcp
```

---

## Status and roadmap

- **Unreleased (next patch)** — `search_clinical_trials` takes `phase` and `study_type`
  (interventional by default) and returns `total_count`; `get_pdb_entry` returns
  `deposit_date` and `released` as separate fields instead of the old `deposited`, which
  actually carried the release date; the numbering install path and the missing-`abcat`
  error now name the `uvx --python 3.14 ...` launcher and the real import error; README
  examples come from real runs; the `numbering` extra is marker-gated so `uv sync` works
  below Python 3.14 again.
- **0.1.0 (this scaffold)** — tool signatures, HTTP clients, error envelopes, smoke tests.
  The PubMed / ClinicalTrials / PDB paths are implemented; responses are normalised but not
  cached.
- [ ] Response cache (SQLite, 24 h TTL) to make repeated agent calls free
- [ ] `search_antibody_structures` — query the PDB by antigen + resolution + antibody type
- [ ] `get_binding_interface` — Fab–antigen contact residues from a PDB entry
- [ ] Streaming for large FASTA/coordinate payloads

Contributions and tool requests are welcome — open an issue with the question you wish your
agent could answer.

## Related projects

- [`abcat`](https://github.com/partrita/abcat) — antibody V/C-domain annotation used by `annotate_antibody`
- [`pubmed-miner`](https://github.com/partrita/pubmed-miner) — literature scoring and MdBook publishing
- [`clinicaltrial-watch`](https://github.com/partrita/clinicaltrial-watch) — change monitoring for tracked trials

## License

MIT © Kim Taeyun
