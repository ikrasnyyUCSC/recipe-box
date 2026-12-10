import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def make(ingredients, title="Scale me"):
    r = client.post("/recipes", json={"title": title, "ingredients": ingredients, "tags": ["t"]})
    assert r.status_code == 200
    return r.json()["id"]


def scaled(rid, factor):
    return client.get(f"/recipes/{rid}/scaled", params={"factor": factor})


def test_basic_scaling_and_shape():
    rid = make(["200 g flour", "2 eggs", "1.5 cups milk"])
    r = scaled(rid, 2)
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == rid and body["title"] == "Scale me" and body["tags"] == ["t"]
    assert body["factor"] == 2
    assert body["ingredients"] == ["400 g flour", "4 eggs", "3 cups milk"]


def test_fractions_and_mixed_numbers():
    rid = make(["1/2 cup sugar", "1 1/2 tsp salt", "½ tsp vanilla"])
    assert scaled(rid, 2).json()["ingredients"] == ["1 cup sugar", "3 tsp salt", "1 tsp vanilla"]


def test_fractional_factor_rounds():
    rid = make(["200 g flour", "1 egg"])
    assert scaled(rid, 0.5).json()["ingredients"] == ["100 g flour", "0.5 egg"]
    assert scaled(rid, 1 / 3).json()["ingredients"][0] == "66.67 g flour"


def test_non_numeric_lines_unchanged():
    rid = make(["salt to taste", "", "  pinch of pepper"])
    assert scaled(rid, 3).json()["ingredients"] == ["salt to taste", "", "  pinch of pepper"]


def test_original_not_modified():
    rid = make(["100 g oats"])
    scaled(rid, 5)
    assert client.get(f"/recipes/{rid}").json()["ingredients"] == ["100 g oats"]


def test_unit_attached_to_number():
    rid = make(["200g flour"])
    assert scaled(rid, 2).json()["ingredients"] == ["400g flour"]


@pytest.mark.parametrize("bad", ["0", "-1", "nan", "inf", "1e308", "1001", "0.0001"])
def test_invalid_factor_400(bad):
    rid = make(["1 egg"])
    assert scaled(rid, bad).status_code == 400


def test_missing_or_non_numeric_factor_422():
    rid = make(["1 egg"])
    assert client.get(f"/recipes/{rid}/scaled").status_code == 422
    assert scaled(rid, "abc").status_code == 422


def test_unknown_recipe_404():
    assert scaled(999999, 2).status_code == 404


def test_huge_values_never_500():
    rid = make(["2 eggs", "9" * 400 + " g flour", "9" * 5000 + " g x"])
    assert scaled(rid, 1000).status_code == 400
    # 400-digit quantities are now scaled exactly (no float), so they succeed.
    rid2 = make(["9" * 400 + " g flour"])
    r = scaled(rid2, 2)
    assert r.status_code == 200
    assert r.json()["ingredients"] == [str(2 * int("9" * 400)) + " g flour"]
    assert scaled(make(["2 eggs"]), 1e308).status_code == 400


def test_ranges_scale_both_ends():
    rid = make(["2 to 3 cups water", "1-2 cups milk", "1\u20132 tbsp oil", "1/2 - 1 tsp salt"])
    assert scaled(rid, 2).json()["ingredients"] == [
        "4 to 6 cups water", "2-4 cups milk", "2\u20134 tbsp oil", "1 - 2 tsp salt",
    ]


def test_hyphenated_non_range_left_alone_beyond_quantity():
    rid = make(["2-inch piece ginger"])
    assert scaled(rid, 2).json()["ingredients"] == ["2-inch piece ginger"]


def test_tiny_results_keep_precision():
    rid = make(["2.5 g saffron", "200g flour"])
    ing = scaled(rid, 0.001).json()["ingredients"]
    assert ing == ["0.0025 g saffron", "0.2g flour"]
    assert scaled(make(["0.0001 g x"]), 0.001).json()["ingredients"] == ["0.0000001 g x"]


def test_all_unicode_fractions_and_only_leading():
    rid = make(["\u215d cup a", "1\u00bd cup b", "1 cup half-and-half \u00bd", "\u2155 tsp c"])
    assert scaled(rid, 8).json()["ingredients"] == [
        "5 cup a", "12 cup b", "8 cup half-and-half \u00bd", "1.6 tsp c",
    ]


def test_big_integers_are_exact_at_factor_one():
    big = "1" + "0" * 300
    rid = make([f"{big} g", "12345678901234567 g", "12345678901234567.5 g"])
    assert scaled(rid, 1).json()["ingredients"] == [
        f"{big} g", "12345678901234567 g", "12345678901234567.5 g",
    ]
    assert scaled(rid, 2).json()["ingredients"][1] == "24691357802469134 g"


@pytest.mark.parametrize("ok", [0.001, 1000])
def test_boundary_factors_accepted(ok):
    rid = make(["2 eggs"])
    assert scaled(rid, ok).status_code == 200


def test_range_followed_by_compound_scales_first_only():
    rid = make(["1 - 2-inch cubes"])
    assert scaled(rid, 3).json()["ingredients"] == ["3 - 2-inch cubes"]


def test_chains_are_not_ranges_first_scaled_or_line_unchanged():
    rid = make(["1 to 2 to 3 cups", "1-2-3 g x"])
    assert scaled(rid, 3).json()["ingredients"] == ["3 to 2 to 3 cups", "1-2-3 g x"]
