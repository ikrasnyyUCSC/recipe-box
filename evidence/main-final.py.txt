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
import math
import re
import sqlite3
import unicodedata
from decimal import Decimal, localcontext
from fractions import Fraction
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


MIN_FACTOR = 0.001
MAX_FACTOR = 1000.0

_VULGAR = "\u00bc\u00bd\u00be\u2150-\u215e"  # all single-char vulgar fractions
_NUM = (
    rf"\d+\s*[{_VULGAR}]|[{_VULGAR}]"  # "1\u00bd", "\u00bd"
    r"|\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+"  # "1 1/2", "1/2", "2.5", "200"
)
_RANGE_SEP = r"(?:\s+to\s+|\s*[-\u2013\u2014]\s*)"
# Only the leading quantity (or leading TWO-ended range) of the line is matched.
# Range rule: "A - B" / "A to B" is a range only when B is not itself part of a longer
# chain ("1 to 2 to 3", "1-2-3") or a hyphenated compound ("2-inch"); otherwise only the
# first number is scaled and the rest of the line is left untouched.
_NOT_CHAIN = rf"(?!\s*[-\u2013\u2014]\s*[\d.{_VULGAR}]|\s+to\s+[\d.{_VULGAR}]|[-\u2013\u2014]\w)"
_QTY_RE = re.compile(
    rf"^(?P<pre>\s*)(?P<a>{_NUM})"
    rf"(?:(?P<sep>{_RANGE_SEP})(?P<b>{_NUM}){_NOT_CHAIN})?(?=\s|[A-Za-z]|$)"
)
_VULGAR_RE = re.compile(rf"[{_VULGAR}]")


def _parse_qty(raw: str) -> Fraction:
    total = Fraction(0)
    m = _VULGAR_RE.search(raw)
    if m:
        total += Fraction(unicodedata.numeric(m.group())).limit_denominator(100)
        raw = raw[: m.start()].strip()
    if raw:
        parts = raw.split()
        total += sum((Fraction(p) for p in parts), Fraction(0))
    return total


def _format_qty(value: Fraction) -> str:
    """Exact decimal text (no float): 2 places, trailing zeros stripped, for values >= 0.01;
    3 significant digits (plain notation) below that. factor=1 is the identity for any size."""
    if value == 0:
        return "0"
    if value >= Fraction(1, 100):
        n = (value.numerator * 200 + value.denominator) // (2 * value.denominator)  # half-up, x100
        whole, frac = divmod(n, 100)
        return str(whole) + (f".{frac:02d}".rstrip("0") if frac else "")
    with localcontext() as ctx:
        ctx.prec = 3
        d = Decimal(value.numerator) / Decimal(value.denominator)
    return format(d, "f")


def _scale_ingredient(line: str, factor: Fraction) -> str:
    """Scale the leading quantity (or range) of an ingredient like "200 g flour".

    Lines with no leading number (e.g. "salt to taste") are returned unchanged.
    Raises ValueError/OverflowError if the result cannot be represented.
    """
    m = _QTY_RE.match(line)
    if not m:
        return line
    try:
        out = m.group("pre") + _format_qty(_parse_qty(m.group("a")) * factor)
        if m.group("b"):
            out += m.group("sep") + _format_qty(_parse_qty(m.group("b")) * factor)
    except ZeroDivisionError:
        return line
    return out + line[m.end():]


@app.get("/recipes/{recipe_id}/scaled")
def scaled_recipe(recipe_id: int, factor: float):
    if not math.isfinite(factor) or not (MIN_FACTOR <= factor <= MAX_FACTOR):
        raise HTTPException(
            status_code=400,
            detail=f"factor must be a number between {MIN_FACTOR:g} and {MAX_FACTOR:g}",
        )
    with closing(get_db()) as conn:
        row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown recipe")
    recipe = _row_to_recipe(row)
    f = Fraction(str(factor))
    try:
        recipe["ingredients"] = [_scale_ingredient(i, f) for i in recipe["ingredients"]]
    except (OverflowError, ValueError):
        raise HTTPException(status_code=400, detail="a quantity is too large to scale")
    recipe["factor"] = factor
    return recipe
