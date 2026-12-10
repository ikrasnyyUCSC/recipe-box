# Week 8 Writeup — Recipe Box: Concurrent Agents + Generator–Critic

**Tooling:** Claude Code (desktop app). A main session (Claude Opus 5.5) acted as the
orchestrator and launched subagents: two concurrent workers (Claude Sonnet), one generator
(Claude Sonnet) and one critic (Claude Opus). **Result:** Tasks 1, 2 and 3 are
implemented; `pytest` gives **44 passed**.

## Part I — Concurrent agents

**Tasks:** Task 1 *Shopping list* (Agent A) and Task 2 *Tag filter* (Agent B).

**Worktree setup.** I launched both agents **at the same time** in the background. Each ran
in its own git worktree created by Claude Code's worktree isolation, the same mechanism as
`git worktree add ../recipe-task-a -b task-a`:
- `.claude/worktrees/agent-ad7b…` for Agent A
- `.claude/worktrees/agent-a9b2…` for Agent B

Both started from the same base commit (`2f802da`). Agent A finished in about 41 s and
Agent B in about 36 s, so their runs overlapped almost entirely. Each agent's uncommitted
diff was exported (`evidence/task-a-shopping-list.patch`, `evidence/task-b-tag-filter.patch`)
and both were landed into this tree. `git apply --check` passed for both and applied
cleanly. The suite then gave 19 passed (3 original + 9 from A + 7 from B). The temporary
worktrees and their branches were removed afterwards.
`evidence/make-branches.sh` replays this as real `task-a` / `task-b` branches with merge commits.

**How I kept them from colliding.** Both tasks touch `main.py`, so each prompt fenced the
agent's edit zone:

| | Agent A (shopping list) | Agent B (tag filter) |
|---|---|---|
| `main.py` | **append only**, after `get_recipe` | **only** the body of `list_recipes` (middle of the file) |
| Imports | don't touch; flag any as a collision risk | same |
| Tests | new file `test_shopping_list.py` | new file `test_tag_filter.py` |
| `test_main.py` | do not edit | do not edit |
| git | no commits, no branches | same |

Both agents were also told what the other was doing.

**Collisions and risks observed:**
- **Git level:** none. The edits landed in different hunks, and neither agent added an import.
- **Shared runtime state:** both test suites write to the same `recipes.db`. Agent B
  avoided order dependence with uuid-based tags and exact-id assertions. Agent A created its
  own recipes and never asserted global counts. Without those rules, B's tests could break
  on rows left behind by A.
- **Semantic risk** (beyond what git checks): Agent B added a 400 for `?tag=` (empty). Any
  client that sends an empty tag to mean "all" would break. Two agents working blind can
  each make reasonable choices that are inconsistent with each other. Here they happen to
  be consistent: both return 400 for empty input.
- `static/index.html` was edited only by B. A shared file with no assigned owner is the
  most likely place for a real conflict.

## Part II — Generator–critic loop (Task 3, ingredient scaling)

Full transcript: `evidence/generator-critic-transcript.md`. Code snapshots after each
round are in `evidence/`.

**Rubric given to the critic:**
- Correctness (math, formats, errors).
- Tests (meaningful success and failure coverage that would catch regressions).
- Clarity.

Output: `ACCEPT` or `REVISE` with numbered findings, each with a repro.

| Round | Generator | Critic verdict | Tests |
|---|---|---|---|
| 1 | Initial: decimals, fractions, mixed numbers, a few unicode fractions, factor ≤ 0 → 400 | **REVISE.** (1) `factor=1e308` → **500** OverflowError; (2) `"2 to 3 cups"` ×2 → `"4 to 3 cups"` (inverted range); (3) tiny values clamped to `"0.01"`; (4) `⅝` unscaled, `½` rewritten mid-line; (5) missing tests | 31 |
| 2 | Revision 1: factor limited to 0.001–1000, both ends of a range scaled, 3 significant digits for tiny values, all vulgar fractions, regression tests | **ACCEPT** with notes: float formatting corrupts integers over 15 digits even at factor=1; no boundary tests; `"1 to 2 to 3"` half-scaled | 39 |
| 3 | Revision 2: exact `Fraction`/`Decimal` arithmetic (factor=1 is the exact identity), boundary tests, documented range rule | **ACCEPT** (cosmetic notes only) | 44 |

**Two revision rounds.** Round 2 accepted with notes. I sent one more revision anyway,
because note 1 was a real correctness bug: scaling by 1 must not change a number.

**Known limitations** (round-3 notes, left as-is because they are cosmetic or rare):
- `"9.9999 g"` ×0.001 prints `"0.0100 g"`.
- `"1 to 2. Chop"` scales only the first number.
- Values below 0.01 use half-even rounding.

## Autonomy levels and supervision

| Agent | Autonomy | Supervision |
|---|---|---|
| A, B (workers) | Edit and run tests freely **inside their own worktree**; no git commits; fenced edit zones | Ran unattended. I read both reports, ran `git apply --check`, then landed the work and ran the full suite myself |
| Generator | Edit `main.py`'s scaling code and `test_scaling.py` only; run pytest; no git | Never saw the critic directly: I relayed each verdict verbatim and chose when to stop |
| Critic | **Read-only** on the project (scratch scripts in a temp dir only); may run tests and probe | Its "ACCEPT" didn't end the loop by itself. I checked its findings and re-ran `pytest` after the final round (44 passed) |

No agent could commit, push or touch files outside its scope. Landing and merging, the
irreversible steps, stayed with the orchestrator. Committing stays with me (the human).

## What I learned

Splitting the work so the agents don't touch the same files is what kept them from conflicting. The critic agent caught real bugs that the tests didn't.
