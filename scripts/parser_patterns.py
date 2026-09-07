from __future__ import annotations

import re

# Shared code/table recognition rules used by both raw indexing and structured extraction.
# Keep all appendix-specific recognition here so the two build stages cannot drift apart.
ANY_CODE_RE = re.compile(r"\b(?:[A-Z]{1,4}|\d{1,3})\.\d{3,7}\b")
LETTER_CODE_RE = re.compile(r"\b[A-Z]{1,4}\.\d{3,7}\b")
FULL_LETTER_CODE_RE = re.compile(r"^[A-Z]{1,4}\.\d{5}$")
PL7_CODE_RE = re.compile(r"\b1[1-7]\.\d{4,6}\b")
PL8_TABLE_RE = re.compile(
    r"^BẢNG\s+((?:\d+(?:\.\d+)*[A-Z]?|[A-ZĐ]{2,5}\d+))\s*(?::\s*(.*))?$",
    re.IGNORECASE,
)
PL8_CODE_RE = re.compile(
    r"\bBảng\s+(?:\d+(?:\.\d+)*[A-Za-z]?|[A-ZĐ]{2,5}\d+)\b",
    re.IGNORECASE,
)


def code_re_for(appendix: str) -> re.Pattern[str]:
    if appendix == "PL7":
        return PL7_CODE_RE
    if appendix == "PL8":
        return PL8_CODE_RE
    return LETTER_CODE_RE
