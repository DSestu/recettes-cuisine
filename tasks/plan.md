# Implementation Plan: Ingredient & technique IDs

Source spec: none (designed in conversation, 2026-11-30). Task list: `tasks/todo.md`.

## Overview

Turn the plain-text recipe corpus (217 recipes + 50 components) into data:

1. **Ingredient IDs** — every ingredient line maps to canonical IDs from
   `_data/recipe_tags.yml`, plus the quantity/unit the scaler already parses.
   Output is a generated sidecar, rebuilt on every commit.
2. **Technique steps** — every recipe gets a reviewed per-step record
   (technique, duration, active/passive, equipment, ingredients, dependencies).
   Output is a hand-reviewed sidecar, extracted once per recipe by Claude.

Both stay in sync for **new and edited** recipes through pre-commit checks and
the `format-pasted-recipe.md` rule. Consumers (shopping list, cooking timeline,
multi-dish planning) are out of scope here — they get their own plan.

## Architecture Decisions

- **Recipe text stays the source of truth.** No change to how recipes are
  written; IDs live in sidecars. No migration of the 267 files.
- **Ingredient IDs reuse the tag registry.** Entries with `ingredient: true`
  are the ID space (432 today). New optional field: `aliases:` (list).
  One registry, no second vocabulary to drift.
- **Ingredient links are generated, deterministic.** `scripts/generate_ingredient_links.py`
  reuses `parse_line` / `canonical_unit` from `generate_recipe_scaling.py`
  (same pattern as `tests/test_ingredient_parser.py` imports). Longest alias
  wins (`huile d'olive` beats `olives`). Output: `_data/ingredient_links.json`.
- **Rare ambiguous lines get a frontmatter pin**, `ingredient_ids: {"4 c. à soupe d'huile d'olive": [huile d'olive]}`,
  keyed by the line's exact text (not its index, so inserting a line by hand
  never shifts pins). A pin whose line no longer exists fails `--check`.
- **Component references** in an ingredient line (`1 portion de dashi`) link
  to the component by title (`component: Dashi`), so a future shopping list
  can expand it into the component's own ingredients.
- **Hand edits are first-class.** See "What happens on a hand edit" below.
- **Technique steps are extracted, not parsed.** Direction bullets are too
  free-form for regex. Claude extracts them at scaffolding time; a human
  reviews. Stored per recipe in `_data/steps/<slug>.yml` (small, reviewable
  diffs; no merge churn on one big file).
- **Staleness is detected by hash.** Each steps file stores a hash of the
  recipe's directions text. If the directions change, `--check` fails until
  the steps are re-extracted. This is what keeps *edited* recipes in sync.
- **Gates = pre-commit hooks**, same pattern as `generate-recipe-scaling` and
  `validate-seasonality`. No CI exists, so pre-commit is the only gate.

### Line-shape taxonomy the matcher must handle (seen in corpus)

| Shape | Example | Expected output |
|---|---|---|
| Plain | `400 g de morue séchée et salée` | `[morue]`, q=400 g |
| Multi-ingredient | `Sel et poivre` | `[sel, poivre]`, no q |
| Section header | `Pour la frangipane` | `section`, no ids |
| Header + items | `Pour l'accompagnement&nbsp;: 1 kg de pommes de terre, 2 bottes de carottes…` | several ids, q per token |
| Note / memo | `-- (Grand plat, repère mémo):` | `note`, no ids |
| Prep words | `1 oignon émincé` | `[oignon]`, `prep: [emincer]` |

### Steps schema (`_data/steps/<slug>.yml`)

One schema serves two consumers: the « Tableau » recipe grid (a
Cooking-for-Engineers-style view: ingredients down the left, each step a cell
spanning the ingredient rows it combines; chosen style « Cartes », numbered by
reading order, column by column) and the future kitchen planner.

```yaml
source_hash: 3f9a…        # hash of directions text (body or YAML list)
steps:
  - id: s0
    label: "Beurrer un moule"
    before: true          # setup row drawn above the grid; not part of the tree
  - id: s1                # stable within the recipe
    label: "fouetter jusqu'à blanchiment"   # grid cell, French verb phrase, ≤ 30 chars
    inputs:               # what the step combines
      - { line: "4 œufs (blancs et jaunes séparés)", part: jaunes }   # split by part
      - { line: "85 g de beurre mou", qty: "70 g" }                   # split by quantity
      - { line: "150 g de sucre en poudre" }                          # whole line
    technique: fouetter   # id in _data/techniques.yml   (planner)
    active: true          # needs the cook's hands       (planner)
    duration: 5           # minutes, integer             (planner)
    equipment: [saladier] #                              (planner)
  - id: s2
    label: "cuire 1 h"
    detail: "th. 5–6 (160–180 °C)"   # optional: duration or temperature
    inputs: [s1]          # earlier step ids, mixed freely with line inputs
```

- `line` is keyed by the ingredient line's text, normalised like pins, so a
  hand edit of that line orphans the reference and blocks the commit.
  Ingredient ids come from `ingredient_links.json` through the line; the
  step doesn't repeat them.
- **No positions are stored.** The renderer computes columns (step depth in
  the tree) and row order (inputs grouped so each step covers contiguous rows).
- **Validator rules:** every ingredient line is used by exactly one step,
  or split with distinct `part`s or `qty`s that sum to the line's quantity;
  every non-`before` step except the last is used as an input exactly once,
  so the steps form one tree ending in one final step; no step references
  itself or a later step.
- Dependencies for the planner come from the tree (`after:` is gone).

`_data/techniques.yml`: `{ id, label, active, equipment: [] }` — `active` is
the default, overridable per step.

Hand-made reference for the pilot: `tasks/reference/tableau-mock-data.js`
(copied from the mockup thread; `acts` = `[column, firstRow, lastRow, label, detail]`).

## What happens on a hand edit

| You change… | At commit | Fix |
|---|---|---|
| An ingredient line, known ingredient | Links regenerate silently | Nothing |
| An ingredient line, unknown ingredient | Blocked: `file: line: text — aucun ingrédient connu` | Add an alias (or ask Claude) |
| A pinned line's text | Blocked: orphan pin | Update or delete the pin |
| Add, remove or reword an ingredient line | Blocked: a step input no longer matches a line, or a line is used by no step | Re-extract steps |
| A direction bullet | Blocked: steps stale (hash mismatch) | « mets à jour les étapes de X » → Claude re-extracts that one file |
| Title, tags, times, images | Nothing blocks | Nothing |

Bypass: a commit with `--no-verify` or an edit on the GitHub web UI skips the
hooks; the next local commit touching that recipe flags it.

## Dependency graph

```
recipe_tags.yml (+aliases)
   │
   ├── generate_ingredient_links.py ── ingredient_links.json
   │        │                              │
   │        └── --check ── pre-commit hook ┤
   │                                       │
   └── techniques.yml                      │
          │                                │
          └── validate_steps.py ── steps/<slug>.yml (needs ingredient ids)
                   │
                   └── --check (hash) ── pre-commit hook
                                           │
                     format-pasted-recipe.md rule (both checks)
```

## Task List

### Phase 1: Ingredient IDs
- [x] Task 1: Generator produces ingredient links for the corpus, with coverage report
- [x] Task 2: Aliases, pins and `--check` gate
- [x] Task 3: Backfill aliases to 100% coverage, audit false positives
- [x] Task 4: Keep new recipes in sync (pre-commit hook + rule)

### Checkpoint: Ingredient IDs
- [x] `uv run pytest` green; `--check` exits 0 on the whole corpus
- [x] Adding a recipe with an unknown ingredient blocks the commit with a clear message
- [ ] Human review of the false-positive audit

### Phase 2: Technique steps
- [x] Task 5: Techniques registry, steps schema and validator
- [x] Task 6: Pilot extraction on 6 recipes (human quality gate)
- [x] Task 7: Backfill steps for the remaining recipes and components (batches)
- [x] Task 8: Keep new/edited recipes in sync (hash check, hook, rule)

### Checkpoint: Complete
- [x] Every recipe and component has a valid, non-stale steps file
- [x] Both hooks run in `pre-commit run --all-files`
- [ ] Formatting a pasted recipe produces links + steps with no manual step

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Substring false positives (`olives` in `huile d'olive`) | High — wrong shopping list | Longest-match-wins + Task 3 audit listing each id's matched lines |
| Alias collisions (one alias → two ids) | Med | Validator rejects duplicate aliases across entries |
| LLM step extraction is inaccurate (durations, deps) | High — planning is wrong | Pilot + human gate (Task 6) before backfill; durations must reconcile with frontmatter times |
| Backfill of ~260 files is costly | Med | Multi-agent workflow (opted in 2026-11-30), batches of ~50, validator after each batch |
| Directions edited without re-extracting steps | Med | `source_hash` check blocks the commit |
| Registry grows near-duplicates while adding aliases | Med | Prefer alias over new entry; existing tag normalisation rules apply |

## Open Questions

None.

Decided 2026-11-30: no `rayon:` (shopping list only); component lines link by
title; Phase 2 backfill runs as a multi-agent workflow; step durations vs
frontmatter times → warning only (±25%), never blocks.
