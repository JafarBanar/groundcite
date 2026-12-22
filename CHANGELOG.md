# Changelog

## Unreleased

- Fixed: `NUMERIC` read only the first number of a list, so `[3, 7]` passed when source 7
  was not supplied. Every number in the list is now checked.
- Fixed: the same gap in `SOURCE_N` (`Sources 3 and 7`, `[Source 3, 7]`), `BRACKET_ID`
  (`[SB-2231, SB-2240]`) and `THREEGPP` (`TS 38.331 §5.3.5.3 and §5.3.5.4`).
- Added: numeric ranges. `[3-5]` cites sources 3, 4 and 5.
- Added: optional `split` field on `CitationPattern`, for syntaxes that name several
  sources in one citation. Existing patterns work without it.
- Changed: the `ref` group of the built-in regexes now captures the whole list.

## 0.1.0 (2026-09-17)

- First release. `validate`, `guard`, `extract_citations`, `factual_sentences`, `check_quotes`.
- Citation presets: `NUMERIC`, `SOURCE_N`, `BRACKET_ID`, `THREEGPP`, plus `custom()`.
- `groundcite check` command with exit code 1 on failure, `--json` report.
- Zero runtime dependencies.
