# Generator–critic transcript — Task 3 (ingredient scaling)

Generator: Claude Code subagent (Claude Sonnet), allowed to edit `main.py` and `test_scaling.py` only, no git.
Critic: separate Claude Code subagent (Claude Opus), **read-only** (may run pytest and scratch scripts, may not edit), rubric below.
Orchestrator: the main Claude Code session, which relays the critic's findings verbatim to the generator.

Rubric given to the critic: **Correctness** (scaling math, formats, errors), **Tests** (meaningful success and failure coverage, would catch regressions), **Clarity** (readable, documented, consistent with the app). Verdict: `ACCEPT` or `REVISE` plus numbered findings.

## Round 1 — Generator
> Implemented `GET /recipes/{recipe_id}/scaled?factor=N` ... Response shape: `{id, title, tags, ingredients: [scaled strings], factor}` ... Handles integers/decimals, fractions ("1/2 cup"), mixed numbers ("1 1/2 tsp"), unicode fractions, unit attached ("200g flour"); lines with no leading number unchanged; rounded to ≤2 decimals via `Fraction`. Errors: 400 for factor ≤0/nan/inf, 404 unknown recipe, 422 missing/non-numeric. Not handled: ranges like "1-2 cups"; tiny results show as "0.01". **pytest: 31 passed.**
(Code snapshot: `main-after-round1.py.txt`, `test_scaling-round1.py.txt`)

## Round 1 — Critic
```
VERDICT: REVISE
FINDINGS:
1. [medium] [Correctness] Large factor crashes the server with an unhandled OverflowError (500): _format_qty calls float(value) unguarded. Repro: ["2 eggs"], factor=1e308 -> 500; a 400-digit quantity at factor=2 -> 500. Expected: 400, never 500.
2. [medium] [Correctness] Ranges scaled inconsistently: "2 to 3 cups" x2 -> "4 to 3 cups" (inverted range); "1-2 cups" left unscaled silently. Expected: scale both ends or leave the whole line consistent.
3. [medium] [Correctness] Tiny results clamped to "0.01": factor=0.001 on "2.5" -> "0.01" (true 0.0025); factor=1e-9 "200g flour" -> "0.01g flour". Expected: more significant digits for small values, or reject such factors.
4. [low] [Correctness] Unicode fractions incomplete and over-broad: "⅝ cup" not scaled; replacement runs on the whole line ("1 cup half-and-half ½" -> "2 cup half-and-half 1/2").
5. [low] [Tests] No tests for overflow, ranges, tiny values, unmapped unicode; test_unit_attached_to_number asserts "400 g flour".replace(" g","g") instead of the literal.
Notes: 31 pass; decimals, mixed numbers, "1½", "200g", 1/3*3 -> "1 cup" correct; non-quantity lines unchanged; shape matches GET /recipes/{id} + factor; 404 / 400 / 422 correct; stored recipe unchanged.
```

## Round 2 — Generator (revision 1)
> 1. Overflow: factor now restricted to 0.001–1000 (400 outside, incl. nan/inf); route also catches OverflowError/ValueError → 400. Tests: 1e308, factor=1000, 400-digit and 5000-digit quantities.
> 2. Ranges: leading ranges "2 to 3", "1-2", "1–2", "1/2 - 1" scale both ends, separator preserved; hyphenated non-ranges ("2-inch piece ginger") untouched.
> 3. Tiny values: ≥0.01 → 2 decimals; below → 3 significant digits in plain decimal ("2.5 g saffron" ×0.001 → "0.0025 g saffron").
> 4. Unicode fractions: all single-char vulgar fractions (¼ ½ ¾, U+2150–215E incl. ⅝ ⅕), incl. "1½"; only the leading quantity is converted.
> 5. Tests added for all of the above; unit-attached test asserts literal "400g flour".
> Decisions: factor bounds 0.001–1000; only the leading quantity is scaled ("2 cups (480 ml) milk" → only "2"). **pytest: 39 passed.**
(Code snapshot: `main-after-round2.py.txt`, `test_scaling-round2.py.txt`)

## Round 2 — Critic
```
VERDICT: ACCEPT
Non-blocking notes:
1. [low] [Correctness] _format_qty goes through float, so integers with >15 significant digits are corrupted even at factor=1 ("1"+"0"*300+" g" -> "100000000000000005250476…g"; "12345678901234567 g" loses digits). Expected identity at factor=1 (round the Fraction directly).
2. [low] [Tests] No test that boundary factors 0.001 and 1000 return 200 (only the 400 side is tested); a <= vs < change would go unnoticed. (Verified manually they return 200.)
3. [low] [Correctness] Edge mis-parses: "1 - 2-inch cubes" x3 -> "3 - 2-inch cubes"; "1 to 2 to 3 cups" -> "3 to 6 to 3 cups".
Verified: all 5 round-1 findings fixed (bounds, 400 not 500 on huge quantities, ranges incl. "½-1 cup" and "1 1/2 to 2 cups", hyphenated non-ranges untouched, 0.0025 precision, 3 x 1/3 -> "1", ⅝/⅕ handled, trailing ½ untouched). No regressions. 39 pass.
```
Orchestrator decision: the verdict is ACCEPT, but the rubric asks for clarity and robustness, and note 1 is a correctness bug (factor=1 should be the identity). The notes went back to the generator for one more revision.

## Round 3 — Generator (revision 2)
> 1. `_format_qty` no longer uses float: values ≥0.01 are rounded half-up to 2 decimals with exact integer arithmetic on the Fraction; values <0.01 use `Decimal` with 3 significant digits, plain notation. factor=1 is now the identity (300-digit integer, "12345678901234567 g", "12345678901234567.5 g"). A 400-digit quantity at factor 2 now returns 200 with the exact result (test updated); 5000 digits still 400; never 500.
> 2. New test: factors 0.001 and 1000 return 200.
> 3. Range rule documented above `_QTY_RE`: "A - B"/"A to B" is a range only if B isn't part of a longer chain or a hyphenated compound; otherwise only the first number scales ("1 - 2-inch cubes" ×3 → "3 - 2-inch cubes"; "1 to 2 to 3 cups" → "3 to 2 to 3 cups"; "1-2-3 g x" unchanged). Tests for each.
> **pytest: 44 passed.**

## Round 3 — Critic
```
VERDICT: ACCEPT
Verified: factor=1 exact identity for 10^300; 400-digit x2 -> 200 in ~0.1 ms; 1/3 -> "0.33", 2.5x0.001 -> "0.0025", ⅝x3 -> "1.88" (half-up), 1/200 -> "0.005"; range rule as documented; bounds + boundary tests present; 44 pass; no regressions.
Non-blocking notes:
1. [low][Clarity] values just under 0.01 that round up print "0.0100" (e.g. "9.9999 g" x0.001) instead of "0.01".
2. [low][Correctness] range followed by punctuation only half-scaled: "1 to 2. Chop" x2 -> "2 to 2. Chop"; "1 to 2-ish cups" -> "2 to 2-ish cups".
3. [low][Clarity] two rounding modes (half-up >=0.01, half-even below): 0.001225 -> "0.00122".
```
Orchestrator decision: **stop**. Two revision rounds done, critic signed off, and the remaining notes are cosmetic or rare inputs. They're recorded as known limitations in `writeup.md` instead of starting another round.

## Summary
| Round | Generator | Critic | Tests |
|---|---|---|---|
| 1 | initial implementation | REVISE (3 medium, 2 low) | 31 |
| 2 | revision 1: bounds, ranges, small values, unicode, tests | ACCEPT + 3 low notes | 39 |
| 3 | revision 2: exact arithmetic, boundary tests, documented range rule | ACCEPT + 3 cosmetic notes | 44 |
