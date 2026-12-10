"""Recipe Box — starter app for Week 8.

A tiny FastAPI service for recipes and tags, with a static frontend. Use it as the
playground for concurrent multi-agent work and a generator-critic loop.

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload
    # open http://localhost:8000/
Test:
    pytest
"""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_PATH = BASE / "recipes.db"

app = FastAPI(title="Recipe Box")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS recipes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                ingredients TEXT NOT NULL,  -- JSON list of strings
                tags        TEXT NOT NULL   -- JSON list of strings
            )"""
        )
        conn.commit()


init_db()


class RecipeIn(BaseModel):
    title: str
    ingredients: list[str] = []
    tags: list[str] = []


def _row_to_recipe(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": json.loads(row["ingredients"]),
        "tags": json.loads(row["tags"]),
    }


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.post("/recipes")
def create_recipe(recipe: RecipeIn):
    with closing(get_db()) as conn:
        cur = conn.execute(
            "INSERT INTO recipes (title, ingredients, tags) VALUES (?, ?, ?)",
            (recipe.title, json.dumps(recipe.ingredients), json.dumps(recipe.tags)),
        )
        conn.commit()
        rid = cur.lastrowid
    return {"id": rid, **recipe.model_dump()}


@app.get("/recipes")
def list_recipes(tag: str | None = None):
    # Tags live in a JSON-list column, so we filter in Python after loading: exact
    # whole-tag comparison (no LIKE/substring pitfalls), casefolded and stripped,
    # and no SQL string building at all. Fine at this app's scale.
    wanted = None
    if tag is not None:
        wanted = tag.strip().casefold()
        if not wanted:
            raise HTTPException(status_code=400, detail="tag must not be empty")
    with closing(get_db()) as conn:
        rows = conn.execute("SELECT * FROM recipes ORDER BY id").fetchall()
    recipes = [_row_to_recipe(r) for r in rows]
    if wanted is not None:
        recipes = [
            rec for rec in recipes if wanted in {t.strip().casefold() for t in rec["tags"]}
        ]
    return recipes


@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int):
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    return _row_to_recipe(row)


def _parse_ids(raw: str | None) -> list[int]:
    """Parse "1, 2,3" into unique ints in first-seen order.

    Strict policy: a missing/blank value or ANY empty or non-integer segment
    (e.g. "1,,2", "a,b", "-1") is malformed -> 400. Duplicate ids are collapsed.
    """
    if raw is None or not raw.strip():
        raise HTTPException(status_code=400, detail="ids is required, e.g. ids=1,2,3")
    ids: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part.isascii() or not part.isdigit():
            raise HTTPException(
                status_code=400,
                detail=f"malformed ids: {part!r} is not a non-negative integer (expected e.g. ids=1,2,3)",
            )
        n = int(part)
        if n not in ids:
            ids.append(n)
    return ids


@app.get("/shopping-list")
def shopping_list(ids: str | None = None):
    recipe_ids = _parse_ids(ids)
    placeholders = ",".join("?" * len(recipe_ids))
    with closing(get_db()) as conn:
        rows = conn.execute(
            f"SELECT * FROM recipes WHERE id IN ({placeholders})", recipe_ids
        ).fetchall()
    by_id = {r["id"]: _row_to_recipe(r) for r in rows}
    missing = [i for i in recipe_ids if i not in by_id]
    if missing:
        raise HTTPException(
            status_code=404,
            detail="unknown recipe id(s): " + ", ".join(str(i) for i in missing),
        )
    seen: set[str] = set()
    items: list[str] = []
    for rid in recipe_ids:
        for ing in by_id[rid]["ingredients"]:
            name = ing.strip()
            key = name.lower()
            if name and key not in seen:
                seen.add(key)
                items.append(name)
    return {"recipe_ids": recipe_ids, "items": items}
