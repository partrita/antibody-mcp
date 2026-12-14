"""Optional antibody numbering via `abcat` (ANARCI-based).

`abcat` is a separate optional dependency so the base server stays small and installs
anywhere. When it is missing, the tool returns an actionable message instead of failing the
whole conversation.
"""

from __future__ import annotations

import platform
import re
from typing import Any

_ALLOWED = set("ACDEFGHIKLMNPQRSTVWYBXZJUO")
_SCHEMES = ("imgt", "kabat", "chothia", "martin", "aho")

# abcat (and the ANARCI stack under it) requires this interpreter version.
NUMBERING_PYTHON = "3.14"
UVX_ARGS = ["--python", NUMBERING_PYTHON, "--from", "antibody-mcp[numbering]", "antibody-mcp"]


def _fix_hint() -> dict[str, Any]:
    """The launch settings that actually install numbering.

    ``uvx`` runs the server from a throwaway environment: ``pip install abcat``
    or ``uv add`` in another environment never reaches the interpreter that
    raised the import error, so the hint has to change the command instead.
    """
    return {
        "why": (
            "uvx starts this server from a throwaway environment, so installing abcat "
            "elsewhere (pip install abcat, uv add) has no effect on it. Change the "
            "launch command instead."
        ),
        "claude_desktop_config": {
            "mcpServers": {
                "antibody": {
                    "command": "uvx",
                    "args": UVX_ARGS,
                    "env": {"NCBI_EMAIL": "you@example.com"},
                }
            }
        },
        "claude_code": (
            'claude mcp add antibody -- uvx --python 3.14 --from "antibody-mcp[numbering]" '
            "antibody-mcp"
        ),
        "other_clients": (
            'same launcher everywhere: command "uvx", args ["--python", "3.14", "--from", '
            '"antibody-mcp[numbering]", "antibody-mcp"]'
        ),
    }


def _numbering_unavailable(exc: BaseException, residue_count: int) -> dict[str, Any]:
    """Report a failed abcat import with the real cause and the working launcher."""
    missing = getattr(exc, "name", None) if isinstance(exc, ModuleNotFoundError) else None
    if missing:
        reason = f"module '{missing}' is not installed in the Python running this server"
    else:
        reason = f"abcat failed to import (it needs Python {NUMBERING_PYTHON}+)"
    return {
        "error": f"antibody numbering is unavailable: {reason}",
        "import_error": f"{type(exc).__name__}: {exc}",
        "python_running": platform.python_version(),
        "python_required": (
            f"abcat requires Python {NUMBERING_PYTHON}+; the PubMed, trials and PDB tools "
            "run on 3.10+"
        ),
        "fix": _fix_hint(),
        "sequence_length": residue_count,
    }


def clean_sequence(sequence: str) -> str:
    """Normalise whitespace/FASTA headers and reject obvious non-protein input."""
    if not sequence or not sequence.strip():
        raise ValueError("sequence must not be empty")
    lines = [line.strip() for line in sequence.strip().splitlines() if line.strip()]
    if lines and lines[0].startswith(">"):
        lines = lines[1:]
    residues = re.sub(r"[\s\-\.\d]", "", "".join(lines)).upper()
    if not residues:
        raise ValueError("sequence contains no residues")
    invalid = sorted(set(residues) - _ALLOWED)
    if invalid:
        raise ValueError(f"sequence contains non-amino-acid characters: {''.join(invalid)}")
    return residues


def annotate_sequence(sequence: str, scheme: str = "imgt") -> dict[str, Any]:
    residues = clean_sequence(sequence)
    scheme = scheme.lower().strip()
    if scheme not in _SCHEMES:
        raise ValueError(f"scheme must be one of {', '.join(_SCHEMES)}")
    try:
        from abcat import analyze_vdomain  # type: ignore[import-not-found]
    except Exception as exc:  # ImportError, or abcat raising at import time on old Python
        return _numbering_unavailable(exc, len(residues))
    analysis = analyze_vdomain(residues, scheme=scheme)
    if hasattr(analysis, "model_dump"):
        payload: Any = analysis.model_dump()
    elif hasattr(analysis, "dict"):
        payload = analysis.dict()
    else:
        payload = str(analysis)
    return {
        "scheme": scheme,
        "sequence_length": len(residues),
        "analysis": payload,
    }
