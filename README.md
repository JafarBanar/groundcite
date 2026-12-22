# groundcite

[![PyPI](https://img.shields.io/pypi/v/groundcite.svg)](https://pypi.org/project/groundcite/) [![CI](https://github.com/JafarBanar/groundcite/actions/workflows/ci.yml/badge.svg)](https://github.com/JafarBanar/groundcite/actions/workflows/ci.yml) ![Python](https://img.shields.io/pypi/pyversions/groundcite.svg)

Verify in code that an LLM answer cites only the sources it was actually given.

`groundcite` runs after the model has spoken: it extracts the citations from the answer,
checks that each one resolves to a source you supplied, measures how many factual
sentences carry a citation, and optionally verifies quoted spans against the source text.
If anything fails, you refuse instead of returning the answer.

Zero dependencies. Python 3.9+.

```bash
pip install groundcite
```

## Why

A retrieval-augmented system gives the model five passages and asks it to cite them.
The model can still write `[7]`. It can cite `[3]` for a sentence that `[3]` does not
support. It can add a sentence from memory with no citation at all. None of that
looks like an error. A confident answer with a wrong citation survives review and is
only caught when someone opens the document.

`groundcite` makes the failure visible and lets the pipeline say no.

## Use

```python
from groundcite import validate, guard, NUMERIC

sources = [1, 2, 3, 4, 5]          # the ids of the passages you put in the prompt
answer = model(prompt_with_passages)

report = validate(answer, sources, pattern=NUMERIC)
if not report.ok:
    print(report.problems)
    # ['citations not in the supplied sources: 7',
    #  '1 of 4 factual sentences carry no citation (coverage 0.75 < 1.00)']
```

Or the one-liner for a pipeline step:

```python
text, report = guard(answer, sources, refusal="I could not answer that from the documentation.")
return text
```

### Citation styles

| Pattern | Matches | Source ids look like |
|---|---|---|
| `NUMERIC` (default) | `[3]`, `[3][5]` | `3` or `"3"` |
| `SOURCE_N` | `[Source 3]`, `(source 3)` | `3` |
| `BRACKET_ID` | `[SB-2231]`, `[manual_ch4]` | `"sb-2231"` (case-insensitive) |
| `THREEGPP` | `TS 38.331 §5.3.5.3`, `TS 38.331 clause 5.3.5.3` | `"TS 38.331 §5.3.5.3"` |
| `custom(r"...(?P<ref>...)...")` | anything | whatever `ref` captures |

Known limitation in 0.1.0: in a comma list such as `[3, 5]`, `NUMERIC` reads only the first
number, so an unsupplied id later in the list passes. Ask the model for `[3][5]`.

### Quote check

If your prompt asks the model to return a short supporting quote per citation, verify
the quotes really occur in the source (case and whitespace insensitive):

```python
report = validate(
    answer, sources,
    quotes={2: ["520 Nm using a calibrated wrench"]},
    source_texts={1: passage_1, 2: passage_2, ...},
)
```

### Lists and ranges

When one citation names several sources, each of them is checked.

- `NUMERIC` reads `[3, 7]`, `[3; 7]`, `[3 and 7]` and ranges such as `[3-5]`, which
  stands for 3, 4 and 5. A range that runs backwards or spans more than 1000 numbers
  fails the check. `[0-9]` in an answer is read as a range too.
- `SOURCE_N` reads lists after the plural (`Sources 3 and 7`) and lists that end at a
  closing bracket (`[Source 3, 7]`). Otherwise only the first number is read, so
  `Source 3, 40 bolts` cites source 3.
- `BRACKET_ID` reads `[SB-2231, SB-2240]`. Ranges of ids are not supported.
- `THREEGPP` reads further clauses when each one has its own marker:
  `TS 38.331 §5.3.5.3 and §5.3.5.4`. Ranges are not supported: `§5.1-5.3` is read as
  §5.1 only. The plural `clauses 5.1 and 5.2` is not recognised as a citation.
- `custom()` treats each match as one ref. To read lists, build a `CitationPattern` with
  a `split` function that turns the captured text into a list of refs.

### Coverage

By default every factual sentence must carry a citation (`min_coverage=1.0`). Headings,
tables, code blocks and short organising lines like "There are three cases:" are not
counted. Loosen with `min_coverage=0.8`, or check resolution only with
`min_coverage=0.0`.

### Command line, for CI

```bash
groundcite check answer.md --sources 1 2 3 4 5
# OK  citations=3 resolved=3 coverage=1.00 (4/4)

groundcite check answer.md --sources 1 2 3 --pattern bracket-id --json
# exit code 1 when the check fails
```

Run your evaluation set offline, save the answers, and fail the build if any answer
cites something it was not given.

## What it does not do

It does not judge whether a cited source actually supports the sentence. That needs a
model or a human. `groundcite` checks something cheaper: every citation it extracts was
supplied, and every counted sentence carries one. This catches fabricated references.

## The report

```python
Report(
    ok=False,
    pattern="numeric",
    cited_refs=["2", "3", "7"],
    resolved_refs=["2", "3"],
    unresolved_refs=["7"],
    sentence_count=4,
    cited_sentence_count=3,
    coverage=0.75,
    uncited_sentences=["The bolt is made of hardened steel."],
    missing_quotes=[],
    problems=[...],
)
```

`report.to_dict()` is JSON-serialisable.

## Origin

Extracted from [spec-assistant-3gpp](https://github.com/JafarBanar/spec-assistant-3gpp),
a citation-grounded assistant over 3GPP specifications where a wrong clause number is
worse than no answer.

## License

MIT
