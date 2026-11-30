---
description: Format pasted raw recipes / edits in _recipes or _components — fix French spelling, normalize tags against the registry, prefer body Markdown directions; never change quantities, steps, or intent.
globs:
  - _recipes/**/*.md
  - _components/**/*.md
  - _data/recipe_tags.yml
---

# Format pasted raw recipes (autoloaded)

**When this applies:** User pastes a raw recipe and asks to format it, or you create/edit a file in `_recipes/` or `_components/`.

**Hard rule:** Do not change recipe content (quantities, steps, intent). Only structure, spelling, and conventions. All user-visible text stays in French.

## Recipe structure

- **Frontmatter (YAML):** `layout: recipe`, `title: "Titre"` (quoted, proper accents), `image: slug` (**bare slug, no extension** — the site is WebP-only and the layout appends `.webp`), `date: YYYY-MM-DD`. Then `tags:`, `ingredients:` as lists. Optional `components:` (component titles), optional `country:`.
- **`date:` is mandatory** and means *added at* — the day the recipe entered the repo. Always use **today's date** for a new recipe or component; never invent or backdate it. Existing files were backfilled from git history by `scripts/backfill_added_at.py`. Never edit an existing `date:`. The homepage's « Récents » sort reads this field, grouping recipes into one section per calendar month.
- **`servings:` is mandatory** — an integer, the number of people the written quantities feed. Take it from the body's « Pour N personnes » (a range like « Pour 6 à 8 personnes » becomes its lower bound, `6`); default to `4` when the source says nothing. For a yield counted in something other than people, add `servings_unit: "pièces"` (or `parts`/`portions`/`pots`) alongside it. The recipe page's servings stepper divides by this number, so a wrong value rescales every quantity — never guess when the source states a count. Components declare it too; inline components follow their parent recipe's factor, so their own value only matters on the component's own page. `scripts/backfill_servings.py` seeded the existing corpus.
- **`prep_time:` and `difficulty:` are mandatory**; `cook_time:` and `rest_time:` are written only when they apply. All three times are **integers in minutes**. `rest_time` is a single bucket for every passive wait — repos, marinade, dessalage, trempage, réfrigération, macération, levée — summed when there are several (« une nuit » = 720, « 1 jour » = 1440). A range takes its **upper** bound (« 25 à 30 minutes » → 30), the opposite of `servings:`, because the search filters on a maximum. `difficulty:` is `1` (facile), `2` (moyen) or `3` (difficile), judged on technique risk and coordination load rather than duration — an unattended three-hour braise is a 1, a five-minute emulsion that can split is a 2, choux/meringue/fresh pasta/multi-component builds are 3.
  - **Never write the times as prose in the body.** The recipe header renders them as an icon row from the frontmatter, and the total (prep + cook + rest) is computed at render time — never stored. Sentences like « Temps de préparation : 15 min. » were removed from the corpus by `scripts/backfill_times.py`; « Pour N personnes » stays. Run `uv run python scripts/backfill_times.py --check` to validate the whole corpus.
- **`country:` is optional** and drives the homepage's « Pays » grouping — a single quoted French country or region name (`country: "Japon"`), or `country: "Fusion"` for a dish that blends multiple cuisines with no single identifiable origin.
  - **Always try to infer it** when creating or substantially editing a recipe/component, from (in order of confidence): an explicit nationality in the title/text (« italien », « japonais »); a named dish/technique tied to one cuisine regardless of the exact ingredients used (pasta shapes, risotto, gnocchi, tiramisu → Italie; karaage, yakitori, okonomiyaki, ramen, dashi/miso/mirin → Japon; curry + massala → Inde; chakchouka → a Maghreb country); and any context the user gave in their ask (a cookbook's name or origin, a stated cuisine or trip, "c'est une recette de ma grand-mère italienne").
  - **If genuinely ambiguous** (plausibly several origins, or only a borrowed ingredient/format with no named-dish signal, e.g. a soy-and-ginger stir-fry with no single Asian country implied) — ask the user in one grouped question, stating your best guess and reasoning per recipe, rather than silently guessing or silently skipping it.
  - **If still unresolved after asking, or the user says to leave it** — omit `country:` entirely; never invent one.
  - A plain French dish gets `country: "France"` — that is a normal, expected value, not something to avoid.
- **Directions live in two possible places** — Markdown body is preferred; legacy YAML list in frontmatter is still supported.
- **After `---`:** Optional short description ("Pour X personnes", a sentence about the dish) — but never the times, which live in the frontmatter. When using Markdown directions, add a level-2 heading (`## Préparation`) and write full Markdown (paragraphs, bullets, images, tables, sublists).

## Directions: Markdown (preferred) vs list (legacy)

**Preferred — Markdown body.** Omit `directions:` from frontmatter. Body: optional description, then `## Préparation`, then steps as bullet points (`-`, NOT numbered). No blank lines between adjacent bullets. Full Markdown allowed: `:`, **bold**, *italic*, `code`, links, inline images, tables, sublists.

**Legacy — YAML list.** `directions:` in frontmatter as a list. Each item is one step, **no `:` in steps**, keep simple. Use only when no images/tables/sublists are needed.

Components support both forms; prefer body Markdown when content is rich.

**Images in body Markdown:**
- Plain: `![alt](../images/<recipe_slug>/<step>.webp)` — centered, bordered, small (1000 px); the lens-button zoom swaps the URL to `<step>.full.webp` (2400 px) for the fullscreen overlay. Encode each inline image as `<step>.full.webp` once (q88, 2400 w) and let `scripts/generate_inline_small.py` build the small variant.
- Sized via Kramdown IAL: `![alt](url){: width="300px" data-aspect-ratio="16/9" }`.
- Captioned: `<figure class="recipe-inline-image"><figcaption>Caption.</figcaption><img src="..." alt="..."></figure>`.

## Tag management

Canonical registry: `_data/recipe_tags.yml` — a list of `{ id, ingredient }` objects.
- `id` = canonical tag string (ASCII, e.g. `oeufs`, `creme`, `gateau`).
- `ingredient: true` = physical ingredient (shopping list); `false` = dish type / cuisine / method / source / difficulty. Default `true` when uncertain.

**Spelling rule:** ASCII canonical only — `oeufs` not `œufs`, `creme` not `crème`, `huitre` not `huître`, `gateau` not `gâteau`.

**One form per concept:** never both singular and plural for the same idea (`oeufs` only; `oignon` xor `oignons`; etc.). Match accent/ligature variants and singular/plural as the same tag.

**Workflow when touching tags in a recipe/component:**
1. Read `_data/recipe_tags.yml`. For each tag being written: normalize (trim, lowercase, fold accents, match sing/plur), find the matching `id`, use that exact `id` in the file.
2. If no match: add a new entry `{ id: new_tag, ingredient: true|false }` to the registry, then use that `id` in the file. No near-duplicates.
3. When editing, replace any variant tag in the file with the canonical `id` from the registry.

**Cold pass** (on explicit user request: "normalise tous les tags", "fais un cold run"):
- Walk every `.md` under `_recipes/` and `_components/`, canonicalize tag lists against `_data/recipe_tags.yml`, add new entries for genuinely new tags, rewrite `tags:` blocks with canonical `id`s, write back the registry preserving existing `ingredient` values.

## Ingredient links (shopping-list ids)

Every `ingredients:` line must link to at least one ingredient id of `_data/recipe_tags.yml` (`ingredient: true`). `scripts/generate_ingredient_links.py` builds `_data/ingredient_links.json`, and the `generate-ingredient-links` pre-commit hook blocks the commit on any unmatched line.

**After writing or editing a recipe/component, run:**

```bash
uv run python scripts/generate_ingredient_links.py --check
```

For each reported line (`file:index: text — aucun ingrédient connu`), fix it in this order — never by editing the recipe line:

1. **Alias** (preferred) — the ingredient exists under another name: append the name as written to that entry's `aliases:` (`aliases: ["patate"]` on `pommes de terre`). Case, accents, plurals and articles (`de`, `d'`, `à la`…) are ignored by the matcher.
2. **New entry** — a genuinely new ingredient: add `{ id, ingredient: true }` following the tag rules above (ASCII, one form per concept). A product sold as such gets its own id even when its head word exists (`ail en poudre`, `beurre demi-sel`, `bouillon de poulet`).
3. **Pin** — only for a line the matcher gets wrong: `ingredient_ids:` in the recipe's frontmatter, keyed by the line's exact text: `"3 pincées de 4 épices": [quatre-epices]`. An empty list marks a line that names no ingredient.

Also check the **wrong** matches, not just the missing ones: a line linked to its head word when it names a distinct product (`ail` for « ail en poudre ») needs a new entry or alias. `--check` also fails when a pin's line no longer exists, a pin names an unknown id, or two entries claim the same name — fix the pin or the registry.

`_data/recipe_tags.yml` uses CRLF line endings — keep them.

## Recipe steps

Every recipe and component has a step tree in `_data/steps/<slug>.yml` (drives the « Tableau » grid and the kitchen planner). After creating a recipe/component, or editing its directions or ingredient lines, write or re-extract that file following `.claude/rules/recipe-steps.md`, then run:

```bash
uv run python scripts/validate_steps.py --check
```

The `validate-steps` pre-commit hook blocks the commit when a steps file is missing, stale (directions changed since it was written) or no longer matches the ingredient lines.

## Components (sub-recipes)

If the recipe references a sub-recipe (sauce, bouillon, etc.): create `_components/<snake_case>.md` with the same frontmatter/body format. List in the main recipe via `components:` using **exact titles** (e.g. `- Dashi`, `- Sauce aromatique pour Karaage`). Component filenames are snake_case from the title.

## Condiment detection (ask before split)

Before scaffolding, scan the source (OCR text, pasted text, etc.) for sub-preparations that look like a reusable condiment and ask the user whether to split each one into a `_components/` file.

**Trigger heuristics** — flag a sub-preparation when **any** of these holds:

- **Keyword in a subsection title or paragraph start** (FR/EN): `sauce`, `marinade`, `vinaigrette`, `coulis`, `pesto`, `chutney`, `mayonnaise`, `aïoli`, `beurre composé`, `glaçage`, `glaze`, `pickles`, `gomasio`, `tare`, `dashi`, `bouillon`, `fond`, `crème anglaise`, `crème pâtissière`, `caramel`, `sirop`.
- **Structural** — the sub-preparation has its own ingredient list and its own steps, distinct from the main dish flow.
- **Reusability** — the preparation could plausibly be used in another dish (soy-mirin sauce: yes; gratin-specific roux: no).

**Exclusions** (do not flag): one-off seasoning blends tied to this dish only, finishing touches without a proper name, mixes that read as a single step rather than a sub-recipe.

**Ask-before-split protocol:**

1. List **all** candidates in one numbered question to the user — no ping-pong. For each: name, why it triggered (keyword / structure / reusability), and the proposed split filename. Example: *« J'ai détecté : (1) "Sauce aromatique pour karaage" — sous-section avec ingrédients propres, réutilisable → `_components/sauce_aromatique_karaage.md` ; (2) "Marinade" — listée à part → `_components/marinade_karaage.md`. Splitter lesquelles ? »*
2. **If split** → create `_components/<snake>.md` with its own ingredients/steps, add tag `condiment` (plus any other applicable tags), reference from the parent via `components: - <Exact Title>`, and replace the inline block in the parent with a short prose pointer (« Préparer la *Sauce aromatique pour karaage* — voir composant »). Also create `prompts/_components/<snake>.md` per `update-recipe-prompt-gallery.md`.
3. **If kept inline** → leave as-is in the parent recipe, do not add `condiment` anywhere.
4. **If user is ambiguous or silent** → keep inline; never split without explicit confirmation.

**Image policy for split condiments:** if the source has a dedicated photo for the condiment, scaffold it like any recipe (`image: <slug>` bare, WebP derivatives). Otherwise, after writing `prompts/_components/<snake>.md` per `update-recipe-prompt-gallery.md`, generate a fresh image via the ComfyUI prompt workflow without asking the user (`uv run python .claude/skills/implement-recipe-from-image/run.py --mode prompt --slug <snake>` — the skill resolves prompts from both `prompts/_recipes/` and `prompts/_components/`). Then re-encode the resulting `.tmp/comfyui/<id>.png` to `images/<snake>.webp` (Pillow, q90, `method=6`), regenerate the card/hero/full derivatives, and set `image: <snake>` in the component frontmatter. No confirmation needed for image generation when the split component lacks a source photo.

## French spelling

Correct only French spelling (e.g. "Céléri" → "Céleri", "souce" → "sauce"). Never change quantities, cooking steps, or intent.

## Canonical example (preferred — Markdown body directions)

```yaml
---
layout: recipe
title: "Velouté d'asperges"
image: veloute_asperges
date: 2026-08-23
servings: 4
prep_time: 15
cook_time: 20
difficulty: 1

tags:
- repas
- soupe
- asperges
- creme
- chaud

ingredients:
- 600 g d'asperges vertes
- 1 oignon moyen
---
```

Pour 4 personnes.

## Préparation

- Éplucher les asperges et les laver.
- Couper les pointes en lamelles.
- Faire bouillir 1 litre d'eau salée, ajouter les asperges et laisser cuire 15 à 20 minutes.
- Mixer, ajouter un peu de crème si besoin, saler et poivrer.
