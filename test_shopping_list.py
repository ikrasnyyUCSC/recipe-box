from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def make(ingredients, title="R"):
    r = client.post("/recipes", json={"title": title, "ingredients": ingredients})
    assert r.status_code == 200
    return r.json()["id"]


def test_happy_path_order_preserved():
    a = make(["flour", "milk"])
    b = make(["eggs", "sugar"])
    r = client.get(f"/shopping-list?ids={a},{b}")
    assert r.status_code == 200
    assert r.json() == {"recipe_ids": [a, b], "items": ["flour", "milk", "eggs", "sugar"]}


def test_dedup_case_and_whitespace_keeps_first_spelling():
    a = make(["Flour", " milk "])
    b = make(["flour", "MILK", "  Eggs"])
    r = client.get(f"/shopping-list?ids={a},{b}")
    assert r.json()["items"] == ["Flour", "milk", "Eggs"]


def test_dedup_within_single_recipe():
    a = make(["salt", "Salt", "salt "])
    assert client.get(f"/shopping-list?ids={a}").json()["items"] == ["salt"]


def test_duplicate_ids_and_spaces():
    a = make(["x"])
    b = make(["y"])
    r = client.get("/shopping-list", params={"ids": f"{a}, {b} ,{a}"})
    assert r.status_code == 200
    assert r.json() == {"recipe_ids": [a, b], "items": ["x", "y"]}


def test_recipe_without_ingredients():
    a = make([])
    b = make(["rice"])
    assert client.get(f"/shopping-list?ids={a}").json() == {"recipe_ids": [a], "items": []}
    assert client.get(f"/shopping-list?ids={a},{b}").json()["items"] == ["rice"]


def test_malformed_ids_400():
    for bad in ["", "a,b", "1,,2", "1,x", "-1", "1.5", " "]:
        r = client.get("/shopping-list", params={"ids": bad})
        assert r.status_code == 400, bad
        assert r.json()["detail"]


def test_missing_ids_param_400():
    assert client.get("/shopping-list").status_code == 400


def test_unknown_id_404_names_missing():
    a = make(["x"])
    r = client.get(f"/shopping-list?ids={a},99998,99999")
    assert r.status_code == 404
    detail = r.json()["detail"]
    assert "99998" in detail and "99999" in detail


def test_recipes_routes_unaffected():
    a = make(["x"], title="Still works")
    assert client.get(f"/recipes/{a}").json()["title"] == "Still works"
