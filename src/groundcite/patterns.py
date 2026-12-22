"""Citation patterns: how a citation looks inside the answer text.

Each pattern is a compiled regular expression with a named group ``ref``. The
text captured by ``ref`` is normalised with ``normalise`` and compared with the
identifiers of the sources that were supplied to the model.

One citation can name several sources, as in ``[3, 7]``. In that case ``ref``
captures the whole list and ``split`` breaks it into single refs, so that every
source named in the list is checked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional, Pattern


@dataclass(frozen=True)
class CitationPattern:
    """A citation syntax.

    Attributes:
        name: Short label used in reports and on the command line.
        regex: Compiled pattern with a named group ``ref``.
        normalise: Maps the captured ``ref`` text to the canonical identifier
            that source ids are compared against.
        split: Breaks the captured ``ref`` text into single refs, for syntaxes
            where one citation can name several sources. ``None`` means that
            each match is exactly one ref.
    """

    name: str
    regex: Pattern[str]
    normalise: Callable[[str], str]
    split: Optional[Callable[[str], list[str]]] = None

    def find(self, text: str) -> list[str]:
        """Return every normalised, de-duplicated ref found in ``text``, in order."""
        seen: list[str] = []
        for match in self.regex.finditer(text):
            raw = match.group("ref")
            for part in self.split(raw) if self.split else [raw]:
                ref = self.normalise(part)
                if ref not in seen:
                    seen.append(ref)
        return seen


def _strip(value: str) -> str:
    return value.strip()


# Building blocks for lists of numbers. ``_END`` stops a number from being read out
# of something longer: "4th", "4.2" or "2024-05-01".
_END = r"(?!\w|[.\-–—]\d)"
_AND = r"(?:\b(?:and|or)\b|&)"
_RANGE = r"(?:\s*[-–—]\s*|\s+(?:to|through)\s+)"
_ITEM = rf"\d+(?:{_RANGE}\d+)?{_END}"
_SEP = rf"\s*(?:[,;]\s*(?:{_AND}\s*)?|{_AND}\s*)"

# In running text a comma or a spaced dash after a citation often continues the
# sentence ("Sources 3 and 7, 40 bolts"), so a list ends after its "and" part and
# a dash must touch both numbers.
_PROSE_RANGE = r"(?:[-–]|\s+(?:to|through)\s+)"
_PROSE_ITEM = rf"\d+(?:{_PROSE_RANGE}\d+)?{_END}"
_PROSE_REST = (
    rf"(?:{_PROSE_RANGE}\d+{_END})?"
    rf"(?:\s*[,;]\s*{_PROSE_ITEM})*"
    rf"(?:(?:\s*[,;])?\s*{_AND}\s*{_PROSE_ITEM})*"
)

_NUMBER_OR_RANGE_RE = re.compile(rf"(\d+)(?:{_RANGE}(\d+))?", re.IGNORECASE)
_MAX_RANGE = 1000


def _split_numbers(ref: str) -> list[str]:
    """``"1, 3-5"`` -> ``["1", "3", "4", "5"]``.

    A range that runs backwards or spans more than ``_MAX_RANGE`` numbers is kept
    as written. It then matches no numeric source and is reported as unresolved.
    """
    refs: list[str] = []
    for match in _NUMBER_OR_RANGE_RE.finditer(ref):
        first, last = match.groups()
        if last is None:
            refs.append(first)
        # Compare lengths first: int() rejects extremely long digit strings.
        elif max(len(first), len(last)) <= 9 and 0 <= int(last) - int(first) < _MAX_RANGE:
            refs.extend(str(n) for n in range(int(first), int(last) + 1))
        else:
            refs.append(match.group(0))
    return refs


#: ``[3]``, ``[3, 5]``, ``[3][5]``, ``[3-5]`` — plain numeric citations. Refs are
#: the digits; a range stands for every number in it.
NUMERIC = CitationPattern(
    name="numeric",
    regex=re.compile(
        rf"\[\s*(?P<ref>\d{{1,4}}(?:{_RANGE}\d+)?(?=\s*[\],;]|{_SEP}{_ITEM})(?:{_SEP}{_ITEM})*)",
        re.IGNORECASE,
    ),
    normalise=_strip,
    split=_split_numbers,
)

#: ``[Source 3]``, ``(Source 3)``, ``Source 3`` — the style most RAG prompts ask for.
#: Lists are read after the plural (``Sources 3 and 7``) and when a bracket closes
#: right after them (``[Source 3, 7]``). ``Source 3, 40 bolts`` cites only 3.
SOURCE_N = CitationPattern(
    name="source-n",
    regex=re.compile(
        r"\bsource(?P<plural>s)?\s*(?P<ref>\d{1,4}\b(?:"
        rf"(?:{_RANGE}\d+{_END})?(?:{_SEP}{_ITEM})*(?=\s*[\])])"
        rf"|(?(plural){_PROSE_REST}|(?:[-–]\d+{_END})?)"
        r"))",
        re.IGNORECASE,
    ),
    normalise=_strip,
    split=_split_numbers,
)

_ID = r"[A-Za-z][A-Za-z0-9._\-:/]{0,63}"

#: ``[doc-12]``, ``[SB-2231]``, ``[manual_fh16_ch4]`` — any bracketed identifier
#: made of letters, digits, dots, dashes and underscores. Compared case-insensitively.
#: ``[SB-2231, SB-2240]`` names two sources.
BRACKET_ID = CitationPattern(
    name="bracket-id",
    regex=re.compile(rf"\[(?P<ref>{_ID}(?:\s*[,;]\s*{_ID})*)\]"),
    normalise=lambda v: v.strip().lower(),
    split=lambda v: re.split(r"[,;]", v),
)

_CLAUSE_WORD = r"(?:§|section\s+|clause\s+)"
_CLAUSE = r"\d+(?:\.\d+)*[a-zA-Z]?"


def _split_clauses(ref: str) -> list[str]:
    """``"38.331 §5.3, §5.4"`` -> ``["38.331 §5.3", "38.331 §5.4"]``."""
    spec = ref[:6]
    clauses = re.findall(rf"{_CLAUSE_WORD}\s*({_CLAUSE})", ref, re.IGNORECASE)
    return [f"{spec} §{clause}" for clause in clauses]


#: ``TS 38.331 §5.3.5.3``, ``TS 38.331 clause 5.3.5.3`` — 3GPP specification clauses.
#: Further clauses of the same specification are read when each one is marked:
#: ``TS 38.331 §5.3.5.3 and §5.3.5.4``.
THREEGPP = CitationPattern(
    name="3gpp",
    regex=re.compile(
        rf"TS\s*(?P<ref>\d{{2}}\.\d{{3}}\s*{_CLAUSE_WORD}\s*{_CLAUSE}"
        rf"(?:(?:\s*[,;])?(?:\s*{_AND})?\s*{_CLAUSE_WORD}\s*{_CLAUSE}(?!\w|\.\d)"
        r"(?!\s+(?:of|in)\s+(?:3GPP\s+)?TS\b))*)",
        re.IGNORECASE,
    ),
    normalise=lambda v: "TS " + re.sub(
        r"\s*(?:§|section\s+|clause\s+)\s*",
        " §",
        re.sub(r"^\s*TS\s*", "", v.strip(), flags=re.IGNORECASE),
        flags=re.IGNORECASE,
    ),
    split=_split_clauses,
)


def custom(regex: str, name: str = "custom", *, ignore_case: bool = False) -> CitationPattern:
    """Build a pattern from a regular expression that has a named group ``ref``.

    Each match is one ref. For a syntax that lists several sources in one citation,
    construct :class:`CitationPattern` directly and pass ``split``.

    Args:
        regex: Pattern source; must contain ``(?P<ref>...)``.
        name: Label for reports.
        ignore_case: Compile with ``re.IGNORECASE``.

    Raises:
        ValueError: If the expression has no ``ref`` group.
    """
    compiled = re.compile(regex, re.IGNORECASE if ignore_case else 0)
    if "ref" not in compiled.groupindex:
        raise ValueError("custom citation regex must define a named group 'ref'")
    return CitationPattern(name=name, regex=compiled, normalise=_strip)


PRESETS: dict[str, CitationPattern] = {
    p.name: p for p in (NUMERIC, SOURCE_N, BRACKET_ID, THREEGPP)
}
