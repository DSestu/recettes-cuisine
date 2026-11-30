---
description: Extract a recipe's directions into `_data/steps/<slug>.yml` — the step tree that drives the « Tableau » grid and the kitchen planner. Apply when creating a recipe/component or editing its directions or ingredient lines.
globs:
  - _recipes/**/*.md
  - _components/**/*.md
  - _data/steps/*.yml
---

# Recipe steps (`_data/steps/<slug>.yml`)

**When this applies:** you create a recipe or component, edit its directions or its `ingredients:` lines, or `validate_steps.py --check` reports a file missing or stale. One steps file per recipe and per component, named after the `.md` file's stem.

**Hard rule:** the steps file describes the recipe; it never changes it. Don't edit the recipe to make the steps fit.

## Workflow

1. `uv run python scripts/validate_steps.py --show <slug>` — prints the `source_hash`, the ingredient lines to use (exact text) and the directions.
2. Write `_data/steps/<slug>.yml` (format below).
3. `uv run python scripts/validate_steps.py <slug>` — fix until 0 errors. Review any duration warning: fix the durations if they're wrong, otherwise leave it.

## Format

```yaml
# Steps for _recipes/<slug>.md — schema: scripts/validate_steps.py
source_hash: "<from --show>"   # always quoted
steps:
  - id: s0
    label: "Préchauffer le four"
    detail: "180 °C"
    before: true
    technique: prechauffer
    duration: 15
  - id: s1
    label: "fouetter jusqu'à blanchiment"
    inputs:
      - { line: "4 œufs (blancs et jaunes séparés)", part: jaunes }
      - line: "150 g de sucre en poudre"
    technique: fouetter
    duration: 5
  - id: s2
    label: "cuire"
    detail: "30 min, th. 6"
    inputs: [s1]
    technique: cuire-four
    duration: 30
```

## How to cut the directions into steps

- **A step is one action on one set of things**, as a cook would name it: « fouetter jusqu'à blanchiment », « monter en neige », « incorporer ». A direction bullet often holds several steps; split it. Two actions in a row on the same mixture with nothing joining in may stay one step (« mélanger, laisser refroidir »).
- **The steps form one tree.** Each step lists what it combines in `inputs`: ingredient lines and earlier step ids. Every step except the last feeds exactly one later step; the last step is the dish (usually « servir », « saupoudrer, servir », « cuire »). Parallel preparations (a sauce, a garnish, a side dish) are separate branches that join where the recipe brings them together — at the latest in the final step.
- **Order** steps as the recipe reads; a step only references steps above it. Ids are `s1`, `s2`… in that order (`s0`, `s00`… for `before` rows).
- **Order `inputs`** the way the recipe brings things together: the branch the recipe started first comes first (« verser le bouillon sur le roux » → the bouillon branch, begun earlier, before the roux), then ingredient lines in the order they're added. The grid stacks rows in this order, so it decides whether the table reads top-down like the recipe.
- **`before: true`** for setup with no ingredient flowing into the dish: « Préchauffer le four », « Beurrer un moule », « Faire bouillir de l'eau » when the water is not an ingredient line. They take no step inputs and feed nothing. If the setup uses an ingredient line (butter for the mould), give it that line (with a `qty` or `part` if the line is shared).
- **Steps with no ingredient joining** are fine (« cuire 1 h », « filmer, réfrigérer » with only the previous step as input).

## Ingredient lines

- Use the **exact line text** printed by `--show` (`line:` is matched like pins: `&nbsp;` and curly quotes are normalised, nothing else).
- **Every ingredient line is used exactly once.** Section headers (« Pour la pâte ») are not ingredient lines and are not listed by `--show`.
- **A line used in several steps is split**, every use carrying either:
  - a distinct `part` — for separated eggs (`part: jaunes` / `part: blancs`), a line holding several ingredients (« Pour l'accompagnement : 1 kg de pommes de terre, 2 bottes de carottes… » → `part: pommes de terre`, `part: carottes`…), « Sel et poivre » used at different moments (`part: sel` / `part: poivre`), or « la moitié » / « le reste » (`part: moitié`, `part: reste`);
  - or a `qty` in the line's own unit, when the recipe gives the amounts — the quantities must add up to the line's (« 85 g de beurre mou » → `qty: "70 g"` + `qty: "15 g"`).
- **Seasoning used throughout** (« Sel », « Poivre du moulin »): attach it once, to the step where the recipe first seasons. Split only when the seasoning goes into two different branches.
- **Optional / alternative lines** (« (Option) 5 bouchons de Marsala… », « ou 2 c. à c. d'extrait de vanille ») go with the line they replace, in the same step.
- An ingredient the directions never mention goes to the step where it obviously belongs (garnish → final step).

## Fields

| Field | Rule |
|---|---|
| `label` | French, lowercase verb phrase, **≤ 30 characters**, no full stop: « monter en neige bien ferme », « ajouter le chocolat fondu ». Setup rows (`before`) start with a capital: « Beurrer un moule ». |
| `detail` | optional: time, temperature, doneness cue — « 4 h min. », « th. 5–6 (160–180 °C) », « jusqu'à blanchiment » if the label is full. |
| `technique` | the main technique, an id from `_data/techniques.yml`. Pick the closest; add an entry there only for a genuinely new technique (ASCII id, French label, `active`, `equipment`). |
| `duration` | integer minutes, realistic for a home cook: the time written in the directions if any, otherwise an estimate (chop an onion 3, whisk whites 5, preheat oven 15). Passive waits get their full length (rest 240, dessalage 720, « une nuit » 720). |
| `active` | only when it differs from the technique's default (e.g. `mijoter` while stirring constantly → `active: true`). |
| `equipment` | only when it differs from or adds to the technique's default. |

The durations should add up roughly to the frontmatter's `prep_time + cook_time + rest_time`; the validator warns beyond 25%.

## Components

A recipe that lists a component (`components:`) and uses it in a step references the component's ingredient line if there is one (« 50 ml de dashi »); otherwise the component is not an input. The component has its own steps file, built the same way.
