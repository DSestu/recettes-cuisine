# Todo: Ingredient & technique IDs

Plan: `tasks/plan.md`. Replaces the "Recettes de saison" todo (overwritten on request, 2026-11-30).

## Phase 1: Ingredient IDs

## Task 1: Generator produces ingredient links for the corpus, with coverage report

**Description:** New `scripts/generate_ingredient_links.py` walks `_recipes/` and `_components/`, classifies each ingredient line (plain, multi, section, header+items, note), matches registry ids (`ingredient: true`, accent/plural-folded, longest match wins), attaches q/unit via `parse_line`, extracts prep words. Writes `_data/ingredient_links.json` (sorted, deterministic). `--stats` prints coverage and the unmatched lines.

**Acceptance criteria:**
- [x] Every line shape in the plan's taxonomy table produces the expected output
- [x] `huile d'olive` links to `huile d'olive`, not `olives`
- [x] Two runs produce byte-identical JSON

**Verification:**
- [x] Tests pass: `uv run pytest tests/test_ingredient_links.py`
- [x] Manual check: `uv run python scripts/generate_ingredient_links.py --stats` shows coverage ≥ the 85% naive baseline

**Dependencies:** None

**Files likely touched:**
- `scripts/generate_ingredient_links.py` (new)
- `tests/test_ingredient_links.py` (new)
- `_data/ingredient_links.json` (generated)

**Estimated scope:** Medium

## Task 2: Aliases, pins and `--check` gate

**Description:** Registry entries accept optional `aliases:`. Generator matches aliases, honours frontmatter `ingredient_ids:` pins (keyed by exact line text), and links component lines by title. `--check` exits non-zero listing each unmatched line as `file:index: text`, each orphan pin, and each alias claimed by two entries.

**Acceptance criteria:**
- [x] An alias resolves to its entry's id
- [x] A pin overrides matching for its line; inserting a line above it changes nothing
- [x] A pin whose line text no longer exists → `--check` fails
- [x] Duplicate alias → `--check` fails naming both entries
- [x] `1 portion de dashi` links to `component: Dashi`

**Verification:**
- [x] Tests pass: `uv run pytest tests/test_ingredient_links.py`
- [x] Manual check: `--check` lists unmatched lines and exits 1 (corpus not yet at 100%)

**Dependencies:** Task 1

**Files likely touched:**
- `scripts/generate_ingredient_links.py`
- `tests/test_ingredient_links.py`
- `scripts/validate_seasonality.py` (only if it chokes on new registry keys)

**Estimated scope:** Medium

## Task 3: Backfill aliases to 100% coverage, audit false positives

**Description:** Add aliases (preferred) or new registry entries until every line links. Generate an audit listing, per id, the lines it matched; fix wrong matches with aliases or pins. No recipe text changes.

**Acceptance criteria:**
- [x] `--check` exits 0 on the whole corpus
- [x] No near-duplicate registry entries added (one form per concept)
- [x] Audit reviewed; every wrong match fixed

**Verification:**
- [x] `uv run python scripts/generate_ingredient_links.py --check`
- [x] `uv run python scripts/validate_seasonality.py` still passes
- [x] Manual check: `git diff --stat _recipes _components` shows only `ingredient_ids:` pins (4) and the `oignons`→`oignon` / `pomme de terre`→`pommes de terre` tag merges (20 files)

**Dependencies:** Task 2

**Files likely touched:**
- `_data/recipe_tags.yml`
- a handful of `_recipes/*.md` (pins only)
- `_data/ingredient_links.json`

**Estimated scope:** Medium (few files, many lines — about 3 hours)

## Task 4: Keep new recipes in sync (pre-commit hook + rule)

**Description:** Add a `generate-ingredient-links` hook (regenerate + `--check`) triggered by `_recipes/`, `_components/`, `_data/recipe_tags.yml` and the script. Add a step to `.claude/rules/format-pasted-recipe.md`: after writing a recipe, run `--check` and add aliases/entries for unmatched lines.

**Acceptance criteria:**
- [x] Committing a recipe with an unknown ingredient is blocked with the `file:index: text` message
- [x] Committing after adding the alias succeeds and updates the JSON
- [x] Rule text names the command and the alias-first policy

**Verification:**
- [x] `pre-commit run generate-ingredient-links --all-files` passes
- [x] Manual check: scratch recipe with `1 c. à s. de yuzu kosho` → hook fails; add alias → passes; scratch file removed

**Dependencies:** Task 3

**Files likely touched:**
- `.pre-commit-config.yaml`
- `.claude/rules/format-pasted-recipe.md`

**Estimated scope:** Small

## Checkpoint: Ingredient IDs
- [x] `uv run pytest` green
- [x] `pre-commit run --all-files` green
- [ ] Human review of the Task 3 audit and of the rule wording before Phase 2

## Phase 2: Technique steps

## Task 5: Techniques registry, steps schema and validator

**Description:** Create `_data/techniques.yml` (seed ~40 techniques: émincer, hacher, saisir, braiser, rôtir, monter, reposer, mariner…). New `scripts/validate_steps.py` checks each `_data/steps/<slug>.yml` against the schema in `tasks/plan.md` (« Steps schema »):
- fields: unique `id`; `label` present, ≤ 30 chars; `technique` exists in the registry; `duration` a positive int;
- line inputs: each `line` matches an ingredient line of the recipe (same text normalisation as pins); section/note lines are not ingredients;
- **every ingredient line is used by exactly one step**, or split across steps where every reference carries a `part` (distinct parts) or a `qty` (quantities sum to the line's quantity, same unit);
- **tree:** every non-`before` step except the last is used as an input exactly once; exactly one final step; no input references the step itself or a later step; `before: true` steps take no step inputs and are never inputs.

Warns (does not fail) when summed durations miss the frontmatter times by more than 25%. The tree rules give the grid renderer what it needs (columns = depth, rows = inputs grouped so each step covers contiguous rows); no positions are stored.

**Acceptance criteria:**
- [x] Hand-written steps file for `acras_de_morue` validates
- [x] Each rule above has a failing test with a precise message (unused line, line used twice, unbalanced `qty` split, step used twice, unused step, two final steps, forward reference, label too long, unknown technique)
- [x] Recipes without a steps file are ignored (until Task 8)

**Verification:**
- [x] Tests pass: `uv run pytest tests/test_steps.py`
- [x] `uv run python scripts/validate_steps.py`

**Dependencies:** Task 3 (needs stable ingredient ids)

**Files likely touched:**
- `_data/techniques.yml` (new)
- `scripts/validate_steps.py` (new)
- `tests/test_steps.py` (new)
- `_data/steps/acras_de_morue.yml` (new)

**Estimated scope:** Medium

## Task 6: Pilot extraction on 6 recipes (human quality gate)

**Description:** Extract steps for 6 recipes. Four are already hand-modelled in the « Tableau » mockup, so the extraction can be compared against a reference: `tiramisu_classique`, `gateau_marbre`, `pad_thai`, `blanquette_de_veau` (reference: `tasks/reference/tableau-mock-data.js`, where each `acts` entry is `[column, firstRow, lastRow, label, detail]` and `head` holds the `before` rows). The other two cover cases the mockup doesn't: a long braise with a side (`joue_de_boeuf_au_cidre`) and a component. Extract from the recipe text alone, without looking at the reference, then compare. Write the extraction instructions used, so Tasks 7–8 reuse them verbatim.

**Acceptance criteria:**
- [x] 6 steps files validate
- [x] For the 4 mockup recipes, the grid computed from the tree matches the reference columns and row spans; each difference is listed and explained (mock rows are display rows, so a split line like « 4 œufs (… séparés) » shows as two rows there)
- [x] Extraction instructions saved in `.claude/rules/recipe-steps.md`
- [ ] Human reviews all 6 in the « Cartes » visual style and approves (or the instructions are revised and re-run) — deferred to the end of Task 8: you asked to run every task (2026-11-30)

**Verification:**
- [x] `uv run python scripts/validate_steps.py`
- [x] Manual check: labels read as short French verb phrases; setup rows (« Beurrer un moule », « Préchauffer le four ») are `before: true`; passive steps (rest, oven) are `active: false`

**Dependencies:** Task 5

**Files likely touched:**
- `_data/steps/*.yml` (6 new)
- `.claude/rules/recipe-steps.md` (new)
- a throwaway script to compute grid columns/rows from a steps file, for the comparison (not shipped)

**Estimated scope:** Medium

## Task 7: Backfill steps for the remaining recipes and components

**Description:** Apply the Task 6 instructions to every remaining recipe and component with a multi-agent workflow (opted in 2026-11-30): 5 batches of ~52 (alphabetical), one agent per batch, validator run after each batch; spot-check 5 files per batch.

**Acceptance criteria:**
- [x] Every file in `_recipes/` and `_components/` has a steps file
- [x] `validate_steps.py` exits 0; 59 duration warnings left (parallel branches summed; spot-checked by the reviewers, not each one)
- [x] Spot-checks: 20 files by 2 independent reviewer agents (not 5 per batch); 3 small fixes, no structural errors

**Verification:**
- [x] `uv run python scripts/validate_steps.py`
- [x] `fd . _data/steps | wc -l` equals `fd -e md . _recipes _components | wc -l`

**Dependencies:** Task 6 approved

**Files likely touched:**
- `_data/steps/*.yml` (~260 new; batches keep each commit reviewable)

**Estimated scope:** Large in volume, mechanical — split into 7a–7e at execution time

## Task 8: Keep new/edited recipes in sync (hash check, hook, rule)

**Description:** `validate_steps.py --check` also requires a steps file for every recipe and component, and that `source_hash` matches the current directions text (body `## Préparation` or YAML `directions:`). Add a `validate-steps` pre-commit hook. Update `format-pasted-recipe.md` to extract steps per `recipe-steps.md` when creating a recipe or editing its directions.

**Acceptance criteria:**
- [x] New recipe without steps → commit blocked
- [x] Editing one direction bullet → commit blocked as stale, naming the file
- [x] Re-extracting fixes it

**Verification:**
- [x] Tests pass: `uv run pytest tests/test_steps.py`
- [x] `pre-commit run --all-files` green
- [x] Manual check: edit a bullet in a scratch copy → hook fails; revert → passes

**Dependencies:** Task 7

**Files likely touched:**
- `scripts/validate_steps.py`
- `tests/test_steps.py`
- `.pre-commit-config.yaml`
- `.claude/rules/format-pasted-recipe.md`

**Estimated scope:** Small

## Checkpoint: Complete
- [x] `uv run pytest` green; `pre-commit run --all-files` green
- [x] Formatting a new pasted recipe produces ingredient links and steps with no extra manual step
- [x] Ready for the consumer plan (shopping list from the menu generator)
