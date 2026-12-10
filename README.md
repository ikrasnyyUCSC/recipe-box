# Starter — Recipe Box

A tiny FastAPI + SQLite service with a static frontend. Your playground for concurrent
agents and a generator–critic loop.

## Setup
```bash
pip install -r requirements.txt
pytest                      # 44 tests should pass
uvicorn main:app --reload   # http://localhost:8000  (UI at /, docs at /docs)
```

## Endpoints
- `POST /recipes` `{ "title": ..., "ingredients": [...], "tags": [...] }`
- `GET /recipes`, `GET /recipes/{id}`
- `GET /recipes?tag=breakfast`: exact, case-insensitive tag filter (Task 2)
- `GET /shopping-list?ids=1,2,3`: merged, de-duplicated ingredients (Task 1)
- `GET /recipes/{id}/scaled?factor=2`: quantities scaled; handles decimals, fractions,
  mixed numbers, unicode fractions and ranges. `factor` must be 0.001–1000 (Task 3)

## Parallel work with git worktrees
```bash
git worktree add ../recipe-task-a -b task-a
git worktree add ../recipe-task-b -b task-b
```

## Files
- `main.py` — the app
- `static/index.html` — minimal UI
- `test_main.py` — pytest suite
- `docs/TASKS.md` — independent tasks (1–3 implemented)
- `test_shopping_list.py`, `test_tag_filter.py`, `test_scaling.py` — tests per task
- `evidence/` — the concurrent agents' patches, the generator–critic transcript and code snapshots
- `writeup.md` — assignment writeup
