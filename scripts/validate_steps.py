#!/usr/bin/env python3
"""Validate `_data/steps/<slug>.yml` against its recipe and `_data/techniques.yml`.

A steps file models a recipe as a tree of steps that drives the « Tableau »
grid (ingredients down the left, each step a cell spanning the rows it
combines) and the future kitchen planner. Schema: `tasks/plan.md`
(« Steps schema »).

    source_hash: 3f9a0c1d2e4b
    steps:
      - id: s0
        label: "Beurrer un moule"        # ≤ 30 chars
        before: true                     # setup row above the grid
        technique: beurrer
        duration: 2
      - id: s1
        label: "fouetter jusqu'à blanchiment"
        detail: "4 h min."               # optional
        inputs:
          - { line: "4 œufs (blancs et jaunes séparés)", part: jaunes }
          - { line: "85 g de beurre mou", qty: "70 g" }
          - s0                           # an earlier step
        technique: fouetter
        duration: 5
        active: true                     # optional, defaults to the technique's
        equipment: [saladier]            # optional

Errors (exit 1):
- unknown key, missing/duplicate `id`, empty or > 30-char `label`, unknown
  `technique`, `duration` not a positive int;
- a `line` input matching no ingredient line (text normalised like pins);
- an ingredient line used by no step, used twice whole, or split unevenly:
  every split reference carries a distinct `part`, or a `qty` and the
  quantities sum to the line's (same unit);
- a step input that is the step itself or a later step;
- tree: every non-`before` step except the last is an input exactly once,
  the last one never; `before` steps take no step inputs and are no input.

Warning only: summed durations differ from prep_time + cook_time + rest_time
by more than 25%.

Also an error: `source_hash` differs from the hash of the recipe's current
directions (the steps are stale). With `--check` (the pre-commit hook), every
recipe and component must have a steps file; without it, missing files are
skipped.

Run: `uv run python scripts/validate_steps.py [--check] [slug ...]`
     `uv run python scripts/validate_steps.py --show <slug>`  (hash, lines, directions)
"""
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml"]
# ///
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_ingredient_links import clean, link_line  # noqa: E402
from generate_recipe_scaling import parse_frontmatter, parse_line  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = [ROOT / "_recipes", ROOT / "_components"]
STEPS_DIR = ROOT / "_data" / "steps"
TECHNIQUES_PATH = ROOT / "_data" / "techniques.yml"

STEP_KEYS = {"id", "label", "detail", "before", "inputs", "technique", "active", "duration", "equipment"}
LINE_KEYS = {"line", "part", "qty"}
MAX_LABEL = 30
DURATION_TOLERANCE = 0.25


def load_techniques(path: Path = TECHNIQUES_PATH) -> dict[str, dict]:
    return {t["id"]: t for t in yaml.safe_load(path.read_text(encoding="utf-8")) or []}


def directions_text(path: Path) -> str:
    """The recipe's directions: body `## Préparation` section, or YAML `directions:`."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.search(r"^## Préparation\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if m:
        body = m.group(1)
    else:
        body = "\n".join(str(d) for d in (parse_frontmatter(path) or {}).get("directions") or [])
    return "\n".join(line.rstrip() for line in body.strip().splitlines())


def directions_hash(path: Path) -> str:
    return hashlib.sha256(directions_text(path).encode("utf-8")).hexdigest()[:12]


def first_quantity(text: str) -> tuple[float, str] | None:
    toks = parse_line(text)
    if not toks:
        return None
    t = toks[0]
    return t["q"], t.get("u") or t.get("sg") or t["cls"]


def validate(data: dict, fm: dict, techniques: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Errors and warnings for one steps file against its recipe frontmatter."""
    errors: list[str] = []
    warnings: list[str] = []
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["`steps:` must be a non-empty list"], warnings

    # Ingredient lines that must be used: items, not section headers or notes.
    items = {clean(line): line for line in item_lines(fm)}

    order = {}
    for i, step in enumerate(steps):
        sid = step.get("id") if isinstance(step, dict) else None
        if not isinstance(sid, str) or not sid:
            errors.append(f"step #{i + 1}: missing `id`")
            continue
        if sid in order:
            errors.append(f"{sid}: duplicate id")
        order.setdefault(sid, i)

    uses: dict[str, list[dict]] = {}       # line key -> references
    consumed: dict[str, list[str]] = {}    # step id -> consumers
    main = [s.get("id") for s in steps if isinstance(s, dict) and not s.get("before")]
    total = 0

    for i, step in enumerate(steps):
        if not isinstance(step, dict) or not isinstance(step.get("id"), str):
            continue
        sid = step["id"]
        for key in step.keys() - STEP_KEYS:
            errors.append(f"{sid}: unknown key `{key}`")
        label = step.get("label")
        if not isinstance(label, str) or not label.strip():
            errors.append(f"{sid}: missing `label`")
        elif len(label) > MAX_LABEL:
            errors.append(f"{sid}: label « {label} » is {len(label)} chars (max {MAX_LABEL})")
        if step.get("technique") not in techniques:
            errors.append(f"{sid}: unknown technique `{step.get('technique')}`")
        duration = step.get("duration")
        if not isinstance(duration, int) or isinstance(duration, bool) or duration <= 0:
            errors.append(f"{sid}: `duration` must be a positive integer (minutes)")
        else:
            total += duration

        for ref in step.get("inputs") or []:
            if isinstance(ref, str):
                if step.get("before"):
                    errors.append(f"{sid}: a `before` step takes no step inputs ({ref})")
                if ref not in order:
                    errors.append(f"{sid}: input {ref} is not a step")
                elif order[ref] >= i:
                    errors.append(f"{sid}: input {ref} is not an earlier step")
                elif steps[order[ref]].get("before"):
                    errors.append(f"{sid}: input {ref} is a `before` step")
                else:
                    consumed.setdefault(ref, []).append(sid)
            elif isinstance(ref, dict) and isinstance(ref.get("line"), str):
                for key in ref.keys() - LINE_KEYS:
                    errors.append(f"{sid}: unknown input key `{key}`")
                key = clean(ref["line"])
                if key not in items:
                    errors.append(f"{sid}: line « {ref['line']} » matches no ingredient line")
                else:
                    uses.setdefault(key, []).append({**ref, "step": sid})
            else:
                errors.append(f"{sid}: input {ref!r} is neither a step id nor {{line: …}}")

    for key, line in items.items():
        refs = uses.get(key, [])
        steps_of = ", ".join(r["step"] for r in refs)
        if not refs:
            errors.append(f"line « {line} » is used by no step")
        elif len(refs) == 1:
            if "part" in refs[0] or "qty" in refs[0]:
                errors.append(f"line « {line} » is split but used only once ({steps_of})")
        elif all("part" in r and "qty" not in r for r in refs):
            parts = [str(r["part"]) for r in refs]
            if len(set(parts)) != len(parts):
                errors.append(f"line « {line} »: duplicate part in {steps_of}")
        elif all("qty" in r and "part" not in r for r in refs):
            whole = first_quantity(line)
            shares = [first_quantity(str(r["qty"])) for r in refs]
            if whole is None or None in shares or {u for _, u in shares} != {whole[1]}:
                errors.append(f"line « {line} »: qty split {[r['qty'] for r in refs]} "
                              f"is not in the line's unit")
            elif abs(sum(q for q, _ in shares) - whole[0]) > 1e-6:
                errors.append(f"line « {line} »: qty split {[r['qty'] for r in refs]} "
                              f"does not add up to the line's quantity")
        else:
            errors.append(f"line « {line} » is used {len(refs)} times ({steps_of}); "
                          f"split it with a distinct `part` or a `qty` on each use")

    for sid in main[:-1]:
        n = len(consumed.get(sid, []))
        if n == 0:
            errors.append(f"{sid}: never used as an input — only the last step may be final")
        elif n > 1:
            errors.append(f"{sid}: used as an input {n} times ({', '.join(consumed[sid])})")
    if main and consumed.get(main[-1]):
        errors.append(f"{main[-1]}: the last step must be final, but feeds {', '.join(consumed[main[-1]])}")

    expected = sum(fm.get(k) or 0 for k in ("prep_time", "cook_time", "rest_time"))
    if expected and total and abs(total - expected) > DURATION_TOLERANCE * expected:
        warnings.append(f"step durations sum to {total} min, frontmatter times to {expected} min")
    return errors, warnings


def item_lines(fm: dict) -> list[str]:
    """The ingredient lines a steps file must use (no section headers or notes)."""
    return [line for line in fm.get("ingredients") or []
            if isinstance(line, str) and "kind" not in link_line(line, {})]


def show(src: Path) -> None:
    """Everything needed to write a steps file, for a human or an agent."""
    fm = parse_frontmatter(src) or {}
    print(f"# {src.relative_to(ROOT)} — {fm.get('title', '')}")
    times = {k: fm[k] for k in ("prep_time", "cook_time", "rest_time") if fm.get(k)}
    # Quoted: an all-digit hash would otherwise load as an int.
    print(f'source_hash: "{directions_hash(src)}"')
    print(f"times: {times}  (sum {sum(times.values())} min)")
    if fm.get("components"):
        print(f"components: {fm['components']}")
    print("\ningredient lines (use the exact text):")
    for line in item_lines(fm):
        print(f"  - {line}")
    print("\ndirections:")
    print(directions_text(src))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="*", help="only validate these steps files")
    ap.add_argument("--show", metavar="SLUG", help="print what is needed to write SLUG's steps file")
    ap.add_argument("--check", action="store_true",
                    help="also require a steps file for every recipe and component (pre-commit)")
    args = ap.parse_args()

    techniques = load_techniques()
    sources = {p.stem: p for d in SOURCE_DIRS for p in sorted(d.glob("*.md"))}
    if args.show:
        if args.show not in sources:
            print(f"no recipe or component named {args.show}")
            return 1
        show(sources[args.show])
        return 0

    paths = sorted(STEPS_DIR.glob("*.yml")) if STEPS_DIR.is_dir() else []
    if args.slugs:
        paths = [STEPS_DIR / f"{slug}.yml" for slug in args.slugs]
    elif args.check:
        paths = sorted({*paths, *(STEPS_DIR / f"{slug}.yml" for slug in sources)})
    errors: list[str] = []
    checked = 0
    for path in paths:
        rel = path.relative_to(ROOT)
        src = sources.get(path.stem)
        if src is None:
            errors.append(f"{rel}: no recipe or component named {path.stem}")
            continue
        if not path.exists():
            errors.append(f"{rel}: missing — write it (see .claude/rules/recipe-steps.md)")
            continue
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            errors.append(f"{rel}: invalid YAML: {e}")
            continue
        if not isinstance(data.get("source_hash"), str):
            errors.append(f"{rel}: source_hash must be a quoted string")
        elif data["source_hash"] != directions_hash(src):
            errors.append(f"{rel}: stale — the directions of {src.relative_to(ROOT)} changed "
                          f"since the steps were written; re-extract them "
                          f"(--show {path.stem} prints the new source_hash)")
        errs, warns = validate(data, parse_frontmatter(src) or {}, techniques)
        errors += [f"{rel}: {e}" for e in errs]
        for w in warns:
            print(f"WARN {rel}: {w}")
        checked += 1
    for e in errors:
        print(e)
    print(f"{checked} steps files checked · {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
