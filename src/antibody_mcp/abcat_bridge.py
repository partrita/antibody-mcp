"""Optional antibody numbering via `abcat` (ANARCI-based).

`abcat` is a separate optional dependency so the base server stays small and installs
anywhere. When it is missing, the tool returns an actionable message instead of failing the
whole conversation.
"""

from __future__ import annotations

import re
from typing import Any

_ALLOWED = set("ACDEFGHIKLMNPQRSTVWYBXZJUO")
_SCHEMES = ("imgt", "kabat", "chothia", "martin", "aho")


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
    except Exception:  # ImportError, or abcat failing at import time on an old Python
        return {
            "error": "antibody numbering requires the optional 'abcat' extra",
            "install": 'uv add "antibody-mcp[numbering]"  # or: pip install abcat',
            "note": "abcat requires Python 3.14+; the rest of this server does not.",
            "sequence_length": len(residues),
        }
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
