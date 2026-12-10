import uuid

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _tag() -> str:
    return "t" + uuid.uuid4().hex[:12]


def _make(title: str, tags: list[str]) -> int:
    r = client.post("/recipes", json={"title": title, "tags": tags})
    assert r.status_code == 200
    return r.json()["id"]


def _ids(resp) -> set[int]:
    assert resp.status_code == 200
    return {rec["id"] for rec in resp.json()}


def test_tag_matches_only_tagged_recipes():
    tag = _tag()
    a = _make("A", [tag, "other"])
    b = _make("B", [tag])
    _make("C", ["other"])
    resp = client.get("/recipes", params={"tag": tag})
    assert _ids(resp) == {a, b}
    assert [r["id"] for r in resp.json()] == sorted([a, b])  # ordered by id


def test_tag_case_and_whitespace_insensitive():
    tag = _tag()
    a = _make("A", [tag])
    assert _ids(client.get("/recipes", params={"tag": f"  {tag.upper()} "})) == {a}


def test_stored_tag_case_insensitive():
    tag = _tag()
    a = _make("A", [tag.upper()])
    assert _ids(client.get("/recipes", params={"tag": tag})) == {a}


def test_no_substring_match():
    tag = _tag()
    a = _make("A", ["break" + tag])
    assert _ids(client.get("/recipes", params={"tag": tag})) == set()
    assert _ids(client.get("/recipes", params={"tag": "break" + tag[:5]})) == set()
    assert _ids(client.get("/recipes", params={"tag": "break" + tag})) == {a}


def test_unknown_tag_returns_empty_list():
    r = client.get("/recipes", params={"tag": _tag()})
    assert r.status_code == 200
    assert r.json() == []


def test_no_param_unchanged():
    tag = _tag()
    a = _make("A", [tag])
    b = _make("B", [])
    resp = client.get("/recipes")
    ids = [r["id"] for r in resp.json()]
    assert {a, b} <= set(ids)
    assert ids == sorted(ids)


def test_empty_tag_is_400():
    for value in ["", "   "]:
        r = client.get("/recipes", params={"tag": value})
        assert r.status_code == 400
        assert "tag" in r.json()["detail"]
