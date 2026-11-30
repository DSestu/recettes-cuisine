"""Coverage for the steps-file validator: one test per rule in `tasks/todo.md` (Task 5)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from validate_steps import directions_hash, directions_text, load_techniques, validate

TECH = load_techniques()
FM = {
    "ingredients": [
        "Pour la pâte",                       # section: not an ingredient
        "200 g de sucre",
        "4 œufs (blancs et jaunes séparés)",
        "85 g de beurre mou",
    ],
    "prep_time": 20,
}


def step(sid, inputs=(), **kw):
    return {"id": sid, "label": kw.pop("label", "mélanger"), "technique": kw.pop("technique", "melanger"),
            "duration": kw.pop("duration", 5), "inputs": list(inputs), **kw}


def good_steps():
    return [
        step("s0", [{"line": "85 g de beurre mou", "qty": "15 g"}], label="Beurrer un moule",
             technique="beurrer", before=True),
        step("s1", [{"line": "4 œufs (blancs et jaunes séparés)", "part": "jaunes"}, {"line": "200 g de sucre"}],
             label="fouetter jusqu'à blanchiment", technique="fouetter"),
        step("s2", [{"line": "4 œufs (blancs et jaunes séparés)", "part": "blancs"}], technique="monter"),
        step("s3", ["s1", "s2", {"line": "85 g de beurre mou", "qty": "70 g"}], label="incorporer"),
    ]


def errors_of(steps, fm=FM):
    return validate({"steps": steps}, fm, TECH)[0]


def test_valid_tree_passes():
    assert errors_of(good_steps()) == []


def test_unused_line():
    steps = good_steps()
    steps[1]["inputs"].pop()  # drop the sugar
    assert errors_of(steps) == ["line « 200 g de sucre » is used by no step"]


def test_line_used_twice_whole():
    steps = good_steps()
    steps[2]["inputs"].append({"line": "200 g de sucre"})
    assert any("used 2 times" in e for e in errors_of(steps))


def test_unbalanced_qty_split():
    steps = good_steps()
    steps[3]["inputs"][2]["qty"] = "60 g"
    assert any("does not add up" in e for e in errors_of(steps))


def test_split_used_only_once():
    steps = good_steps()
    steps[2]["inputs"] = [{"line": "200 g de sucre", "part": "moitié"}]
    steps[1]["inputs"].pop()
    errs = errors_of(steps)
    assert any("split but used only once" in e for e in errs)


def test_step_used_twice():
    steps = good_steps()
    steps.append(step("s4", ["s3", "s1"], label="servir", technique="servir"))
    assert any("s1: used as an input 2 times" in e for e in errors_of(steps))


def test_unused_step_means_two_final_steps():
    steps = good_steps()
    steps[3]["inputs"].remove("s2")
    assert any("s2: never used as an input" in e for e in errors_of(steps))


def test_forward_reference():
    steps = good_steps()
    steps[1]["inputs"].append("s3")
    errs = errors_of(steps)
    assert any("s1: input s3 is not an earlier step" in e for e in errs)


def test_before_step_takes_no_step_input_and_is_no_input():
    steps = good_steps()
    steps[3]["inputs"].append("s0")
    assert any("input s0 is a `before` step" in e for e in errors_of(steps))


def test_label_too_long():
    steps = good_steps()
    steps[3]["label"] = "incorporer délicatement à la spatule"
    assert any("max 30" in e for e in errors_of(steps))


def test_unknown_technique():
    steps = good_steps()
    steps[3]["technique"] = "teleporter"
    assert errors_of(steps) == ["s3: unknown technique `teleporter`"]


def test_line_matching_no_ingredient():
    steps = good_steps()
    steps[1]["inputs"].append({"line": "1 pincée de sel"})
    assert any("matches no ingredient line" in e for e in errors_of(steps))


def test_duration_mismatch_is_only_a_warning():
    steps = good_steps()
    steps[3]["duration"] = 200
    errs, warns = validate({"steps": steps}, FM, TECH)
    assert errs == [] and warns and "frontmatter" in warns[0]


def test_directions_text_reads_body_section(tmp_path):
    p = tmp_path / "r.md"
    p.write_text("---\ntitle: x\n---\n\nPour 4.\n\n## Préparation\n\n- Un.  \r\n- Deux.\n\n## Notes\n\nx\n",
                 encoding="utf-8")
    assert directions_text(p) == "- Un.\n- Deux."


def test_hash_changes_with_directions_only(tmp_path):
    p = tmp_path / "r.md"
    body = "---\ntitle: x\nservings: 4\n---\n\n## Préparation\n\n- Mélanger.\n"
    p.write_text(body, encoding="utf-8")
    h = directions_hash(p)
    p.write_text(body.replace("servings: 4", "servings: 6"), encoding="utf-8")
    assert directions_hash(p) == h  # frontmatter edits don't stale the steps
    p.write_text(body.replace("Mélanger.", "Mélanger longuement."), encoding="utf-8")
    assert directions_hash(p) != h


def test_hash_reads_legacy_yaml_directions(tmp_path):
    p = tmp_path / "r.md"
    p.write_text("---\ntitle: x\ndirections:\n- Un\n- Deux\n---\n", encoding="utf-8")
    assert directions_text(p) == "Un\nDeux"
