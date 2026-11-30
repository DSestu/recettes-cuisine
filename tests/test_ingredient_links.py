"""Coverage for the ingredient-line → id linker.

One case per line shape found in the corpus (see `tasks/plan.md`), plus the
two false-positive traps: a shorter id inside a longer one (`olives` in
« huile d'olive ») and an id inside a unit (`cafe` in « c. à café »).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from generate_ingredient_links import build_index, collect, link_line

INDEX = build_index([
    "morue", "sel", "poivre", "huile", "huile d'olive", "olives", "oignon",
    "ail", "oeufs", "pommes de terre", "pomme", "carottes", "cafe", "the",
    "moules", "beurre", "levure chimique", "farine",
])


def ids(line):
    return link_line(line, INDEX)["ids"]


@pytest.mark.parametrize("line,expected", [
    ("400 g de morue séchée et salée", [{"id": "morue", "q": 400, "u": "g"}]),
    ("Sel et poivre", [{"id": "sel"}, {"id": "poivre"}]),
    ("4 c. à soupe d'huile d'olive", [{"id": "huile d'olive", "q": 4, "u": "cs"}]),
    ("1 c. à café de sel", [{"id": "sel", "q": 1, "u": "cc"}]),
    ("½ c. à c. de levure chimique", [{"id": "levure chimique", "q": 0.5, "u": "cc"}]),
    ("2 œufs, blancs et jaunes séparés", [{"id": "oeufs", "q": 2, "u": "piece"}]),
    ("2 gousses d'ail émincées", [{"id": "ail", "q": 2, "u": "gousse"}]),
    ("100 g de beurre fondu (+ pour le moule)", [{"id": "beurre", "q": 100, "u": "g"}]),
    ("1 c. à s. de xérès", []),
])
def test_items(line, expected):
    assert ids(line) == expected


def test_header_with_items():
    line = "Pour l'accompagnement&nbsp;: 1 kg de pommes de terre, 2 bottes de carottes fanes"
    assert ids(line) == [
        {"id": "pommes de terre", "q": 1, "u": "kg"},
        {"id": "carottes", "q": 2, "u": "botte"},
    ]


@pytest.mark.parametrize("line", ["Pour la frangipane", "Pour le moelleux :", "Garniture :"])
def test_section(line):
    assert link_line(line, INDEX) == {"kind": "section"}


def test_note():
    assert link_line("-- (Grand plat, repère mémo):", INDEX) == {"kind": "note"}


def test_prep_words():
    out = link_line("1 oignon émincé", INDEX)
    assert out == {"ids": [{"id": "oignon", "q": 1, "u": "piece"}], "prep": ["emincer"]}


def test_parens_used_when_nothing_outside():
    assert ids("1 pincée (de sel)") == [{"id": "sel", "q": 1, "u": "pincee"}]


# --- aliases, components, pins, --check problems --------------------------

def test_alias_resolves_to_its_id():
    index = build_index({"oeufs": ["jaune d'oeuf"], "sel": []})
    assert link_line("2 jaunes d'œufs", index)["ids"] == [{"id": "oeufs", "q": 2, "u": "jaune"}]


def test_alias_collision_is_reported():
    errors = []
    build_index({"olives": [], "huile": ["olive"]}, errors=errors)
    assert len(errors) == 1 and "olive" in errors[0] and "olives" in errors[0]


def test_pin_overrides_matching():
    out = link_line("4 c. à soupe d'huile", INDEX, pin=["huile d'olive"])
    assert out["ids"] == [{"id": "huile d'olive", "q": 4, "u": "cs"}]


def write_recipe(tmp_path, body):
    d = tmp_path / "_recipes"
    d.mkdir()
    (d / "r.md").write_text(f"---\n{body}---\n", encoding="utf-8")
    return d


def run(tmp_path, body, registry=None):
    errors = []
    payload = collect(registry or {"sel": [], "huile": [], "huile d'olive": []}, errors,
                      dirs=[write_recipe(tmp_path, body)], root=tmp_path)
    return payload["_recipes/r.md"], errors


def test_component_wins_over_ingredient(tmp_path):
    lines, errors = run(tmp_path, "ingredients:\n- 50 ml de dashi\ncomponents:\n- Dashi\n",
                        registry={"dashi": []})
    assert lines[0]["ids"] == [{"component": "Dashi", "q": 50, "u": "ml"}] and not errors


def test_pin_survives_inserted_line(tmp_path):
    body = ("ingredients:\n- Sel\n- 4 c. à soupe d'huile\n"
            "ingredient_ids:\n  \"4 c. à soupe d'huile\": [huile d'olive]\n")
    lines, errors = run(tmp_path, body)
    assert lines[1]["ids"][0]["id"] == "huile d'olive" and not errors


def test_orphan_and_unknown_pins_fail(tmp_path):
    body = "ingredients:\n- Sel\ningredient_ids:\n  \"ligne disparue\": [huile]\n  Sel: [fleur de sel]\n"
    _, errors = run(tmp_path, body)
    assert any("aucune ligne" in e for e in errors)
    assert any("fleur de sel" in e and "inconnu" in e for e in errors)


def test_unmatched_line_fails(tmp_path):
    _, errors = run(tmp_path, "ingredients:\n- 1 c. à s. de xérès\n")
    assert errors == ["_recipes/r.md:0: 1 c. à s. de xérès — aucun ingrédient connu"]


def test_articles_are_ignored():
    index = build_index(["sauce huitre", "biscuits cuillere"])
    assert link_line("2 c. à s. de sauce d'huître", index)["ids"] == [{"id": "sauce huitre", "q": 2, "u": "cs"}]
    assert link_line("biscuits à la cuillère", index)["ids"] == [{"id": "biscuits cuillere"}]


def test_bold_line_is_a_section():
    assert link_line("**Garnitures**", INDEX) == {"kind": "section"}


def test_empty_pin_silences_the_line(tmp_path):
    _, errors = run(tmp_path, "ingredients:\n- 1 ingrédient exemple\ningredient_ids:\n  1 ingrédient exemple: []\n")
    assert errors == []


def test_pour_clause_is_an_aside():
    assert ids("30 g de beurre + un peu pour le moule") == [{"id": "beurre", "q": 30, "u": "g"}]


def test_cuilleree_unit_is_masked():
    assert ids("1/2 cuillerée à café de sel") == [{"id": "sel", "q": 0.5, "u": "cc"}]
