#!/usr/bin/env python3
"""Generate `_data/ingredient_links.json` — ingredient lines linked to ids.

Every frontmatter `ingredients:` line of `_recipes/` and `_components/` is
matched against the ingredient ids of `_data/recipe_tags.yml` (entries with
`ingredient: true`). Matching is word-based on accent-folded, singularised
words, and the longest id wins, so « huile d'olive » links to `huile d'olive`
rather than `olives`. Quantities come from the scaler's `parse_line`, so the
two generators always agree on what a quantity is.

Schema (one line per file, like `_data/scaling.json`):

    {
      "_recipes/foo.md": [
        {"i": 0, "ids": [{"id": "morue", "q": 400, "u": "g"}]},
        {"i": 4, "ids": [{"id": "oignon", "q": 1, "u": "piece"}], "prep": ["emincer"]},
        {"i": 9, "ids": [{"id": "sel"}, {"id": "poivre"}]},
        {"i": 12, "kind": "section"},
        {"i": 13, "ids": []},                    # unmatched item
        {"i": 14, "ids": [{"component": "Dashi", "q": 1, "u": "portion"}]}
      ]
    }

Matching sources, in priority order:

1. A frontmatter pin, `ingredient_ids: {"<exact line text>": [id, ...]}`, for
   the rare line the matcher gets wrong. Keyed by text, not index, so adding
   a line above it never shifts it.
2. The titles of the components the file lists under `components:` — a line
   naming one links to the component, not to a bought ingredient.
3. Registry ids and their `aliases:`.

`--check` exits 1 when a line is unmatched, a pin no longer matches any line
or names an unknown id, or two registry entries claim the same matching key.

`kind` is omitted for ordinary items; `section` is a sub-heading (« Pour la
pâte »), `note` a memo line (« -- (…) »). `u` is `g`/`kg`/`ml`/`cl`/`dl`/`l`
for mass and volume, `cs`/`cc` for spoons, `pincee`, `piece` when the number
counts the ingredient itself (« 2 œufs »), or the counted container
(`gousse`, `botte`, `sachet`…). `q2` is the upper bound of a range.

Run: `uv run python scripts/generate_ingredient_links.py [--stats] [--check]`
"""
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml"]
# ///
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_recipe_scaling import parse_frontmatter, parse_line, singularize  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = [ROOT / "_recipes", ROOT / "_components"]
TAGS_PATH = ROOT / "_data" / "recipe_tags.yml"
OUT_PATH = ROOT / "_data" / "ingredient_links.json"

WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)
CUILLEREE_RE = re.compile(r"cuill[eè]r[ée]+e?s?\s+[àa]\s+[^\W\d_]+", re.IGNORECASE)

# Past participles that describe how an ingredient is prepared, keyed by
# their folded masculine-singular form, mapped to the technique verb.
PREP_VERBS = {
    "emince": "emincer", "hache": "hacher", "rape": "raper",
    "coupe": "couper", "battu": "battre", "pele": "peler",
    "epluche": "eplucher", "cisele": "ciseler", "fondu": "fondre",
    "concasse": "concasser", "ecrase": "ecraser", "presse": "presser",
    "mixe": "mixer", "grille": "griller", "torrefie": "torrefier",
    "denoyaute": "denoyauter", "egoutte": "egoutter", "rince": "rincer",
    "separe": "separer", "ramolli": "ramollir", "tamise": "tamiser",
    "epepine": "epepiner", "pile": "piler", "degerme": "degermer",
    "effile": "effiler", "decortique": "decortiquer", "dessale": "dessaler",
    "zeste": "zester", "fouette": "fouetter", "blanchi": "blanchir",
    "monde": "monder", "equeute": "equeuter", "lave": "laver",
}


def fold(text: str) -> str:
    """Lowercase, expand ligatures, strip accents."""
    text = text.lower().replace("œ", "oe").replace("æ", "ae")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


# Articles and prepositions carry no identity: « sauce d'huître » and the id
# `sauce huitre` must meet, as must « biscuits à la cuillère » and
# `biscuits cuillere`.
STOPWORDS = {"d", "de", "du", "des", "l", "la", "le", "les", "a", "au", "aux", "en"}


def norm(word: str) -> str:
    """Matching key of one word: folded and singular."""
    return singularize(fold(word))


def words(text: str) -> list[tuple[str, int, int]]:
    """(key, start, end) for every non-stopword of `text`, offsets into `text`."""
    out = []
    for m in WORD_RE.finditer(text):
        key = norm(m.group(0))
        if key not in STOPWORDS:
            out.append((key, m.start(), m.end()))
    return out


Index = dict[tuple[str, ...], tuple[str, str]]  # word keys -> (kind, name)


def build_index(entries: dict[str, list[str]] | list[str], kind: str = "id",
                errors: list[str] | None = None) -> Index:
    """Map each name's (and alias's) word-key sequence to (kind, name).

    The first entry wins a collision; each collision is reported in `errors`.
    """
    if isinstance(entries, list):
        entries = {name: [] for name in entries}
    index: Index = {}
    for name, aliases in entries.items():
        for form in [name, *aliases]:
            key = tuple(w for w, _, _ in words(form))
            if not key:
                continue
            owner = index.setdefault(key, (kind, name))
            if owner[1] != name and errors is not None:
                errors.append(f"{TAGS_PATH.name}: « {form} » ({name}) collides with {owner[1]}")
    return index


def load_registry(path: Path = TAGS_PATH) -> dict[str, list[str]]:
    """Ingredient ids with their aliases."""
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return {
        e["id"]: [a for a in e.get("aliases") or [] if isinstance(a, str)]
        for e in entries if e.get("ingredient") and isinstance(e.get("id"), str)
    }


def clean(line: str) -> str:
    return line.replace("&nbsp;", " ").replace("\xa0", " ").replace("’", "'").strip()


def spoon_unit(span: str) -> str:
    """`cs` for tablespoons, `cc` for teaspoons, from the token's text."""
    s = fold(span)
    if re.search(r"soupe|tbsp|cas\b|c\.?\s*a\s*s\b", s):
        return "cs"
    return "cc"


def quantity(tok: dict, id_key: str) -> dict:
    out: dict = {"q": tok["q"]}
    if "q2" in tok:
        out["q2"] = tok["q2"]
    cls = tok["cls"]
    if cls in ("mass", "volume"):
        out["u"] = tok.get("u") or cls
    elif cls == "spoon":
        out["u"] = spoon_unit(tok["m"])
    elif cls == "pinch":
        out["u"] = "pincee"
    else:
        # The number counts the ingredient itself (« 2 œufs ») or a container
        # (« 2 gousses d'ail », « 1 sachet de levure »).
        noun = norm(tok["sg"].split()[0])
        out["u"] = "piece" if noun == id_key else noun
    return out


def match_ids(ws: list[tuple[str, int, int]], index: Index) -> list[tuple[tuple[str, str], int, int]]:
    """Greedy left-to-right, longest key first. Returns ((kind, name), start, end)."""
    longest = max((len(k) for k in index), default=0)
    matches = []
    i = 0
    while i < len(ws):
        for n in range(min(longest, len(ws) - i), 0, -1):
            ident = index.get(tuple(w for w, _, _ in ws[i:i + n]))
            if ident:
                matches.append((ident, ws[i][1], ws[i + n - 1][2]))
                i += n
                break
        else:
            i += 1
    return matches


def assign_quantities(matches, toks) -> list[dict]:
    """Each match takes the last quantity between the previous match and itself."""
    ids: list[dict] = []
    seen: set[tuple[str, str]] = set()
    used: set[int] = set()
    prev_end = 0
    for (kind, name), start, end in matches:
        entry: dict = {kind: name}
        cands = [k for k, (s, _) in enumerate(toks) if prev_end <= s <= start and k not in used]
        if cands:
            k = cands[-1]
            used.add(k)
            entry.update(quantity(toks[k][1], words(name)[0][0]))
        if (kind, name) not in seen:
            seen.add((kind, name))
            ids.append(entry)
        prev_end = end
    return ids


def link_line(line: str, index: Index, pin: list[str] | None = None) -> dict:
    """Classify one ingredient line and link it to ids.

    `pin` replaces matching with the given ids; the line's first quantity
    goes to the first of them.
    """
    text = clean(line)
    if text.startswith("--"):
        return {"kind": "note"}
    if re.fullmatch(r"\*\*[^*]+\*\*:?", text):  # « **Garnitures** »
        return {"kind": "section"}

    # « Pour la pâte » / « Pour la garniture : 100 g d'olives »
    head = re.match(r"^(?:pour\b[^:]*|[^:\d]+):\s*(.*)$", text, re.IGNORECASE)
    if head:
        if not head.group(1):
            return {"kind": "section"}
        offset = head.start(1)
    elif re.match(r"^pour\b", text, re.IGNORECASE) and not re.search(r"\d", text):
        return {"kind": "section"}
    else:
        offset = 0
    body = text[offset:]

    # Quantity tokens and their offsets. Unit spans (« c. à café ») are masked
    # so their words never match an id (`cafe`, `the`).
    toks: list[tuple[int, dict]] = []
    masked: list[tuple[int, int]] = []
    pos = 0
    for tok in parse_line(body):
        start = body.find(tok["m"], pos)
        if start < 0:
            continue
        pos = start + len(tok["m"])
        toks.append((start, tok))
        if tok["cls"] in ("mass", "volume", "spoon", "pinch"):
            masked.append((start, pos))

    # « cuillerée à café » is a unit the scaler doesn't know: mask it too.
    masked += [(m.start(), m.end()) for m in CUILLEREE_RE.finditer(body)]
    ws = [w for w in words(body) if not any(a <= w[1] < b for a, b in masked)]
    # Parentheses and « pour … » clauses hold side notes (« (+ pour le
    # moule) », « crêpes pour canard laqué »): match them only when nothing
    # else does.
    asides = [(m.start(), m.end()) for m in re.finditer(r"\([^)]*\)", body)]
    asides += [(m.start(), len(body)) for m in re.finditer(r"(?<=\S)\s+pour\b", body, re.IGNORECASE)]
    outside = [w for w in ws if not any(a <= w[1] < b for a, b in asides)]
    if pin is not None:
        matches = []
        ids = [{"id": p} for p in pin]
        if ids and toks:
            ids[0].update(quantity(toks[0][1], words(pin[0])[0][0]))
    else:
        matches = match_ids(outside, index) or match_ids(ws, index)
        ids = assign_quantities(matches, toks)
        spoon = CUILLEREE_RE.search(body)
        for e in ids:
            if e.get("u") == "cuilleree" and spoon:
                e["u"] = spoon_unit(spoon.group(0))

    in_match = lambda s: any(a <= s < b for _, a, b in matches)  # noqa: E731
    prep: list[str] = []
    for m in WORD_RE.finditer(body):
        if in_match(m.start()):
            continue
        w = fold(m.group(0)).rstrip("s")
        if w.endswith("ee"):
            w = w[:-1]
        elif w.endswith(("ue", "ie")):
            w = w[:-1]
        verb = PREP_VERBS.get(w)
        if verb and verb not in prep:
            prep.append(verb)

    out: dict = {"ids": ids}
    if prep:
        out["prep"] = prep
    return out


def collect(registry: dict[str, list[str]], errors: list[str], dirs: list[Path] = SOURCE_DIRS,
            root: Path = ROOT) -> dict[str, list]:
    index = build_index(registry, errors=errors)
    out: dict[str, list] = {}
    for d in dirs:
        for path in sorted(d.glob("*.md")):
            fm = parse_frontmatter(path)
            if fm is None:
                continue
            rel = str(path.relative_to(root))
            titles = [t for t in fm.get("components") or [] if isinstance(t, str)]
            # Components win over a same-named bought ingredient.
            file_index = {**index, **build_index(titles, kind="component")}
            pins = {clean(k): [v] if isinstance(v, str) else list(v)
                    for k, v in (fm.get("ingredient_ids") or {}).items()}
            for k, v in pins.items():
                for ident in v:
                    if ident not in registry:
                        errors.append(f"{rel}: pin « {k} » → {ident} — id inconnu")

            lines, seen = [], set()
            for i, line in enumerate(fm.get("ingredients") or []):
                if not isinstance(line, str):
                    continue
                key = clean(line)
                seen.add(key)
                entry = {"i": i, **link_line(line, file_index, pins.get(key))}
                # An empty pin marks a line that deliberately names no ingredient.
                if "kind" not in entry and not entry["ids"] and pins.get(key) != []:
                    errors.append(f"{rel}:{i}: {line} — aucun ingrédient connu")
                lines.append(entry)
            for k in pins.keys() - seen:
                errors.append(f"{rel}: pin « {k} » — aucune ligne ne correspond")
            out[rel] = lines
    return dict(sorted(out.items()))


def write(payload: dict[str, list]) -> None:
    body = ",\n".join(
        json.dumps(k, ensure_ascii=False) + ": "
        + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        for k, v in payload.items()
    )
    OUT_PATH.write_text("{\n" + body + "\n}\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", action="store_true", help="list every problem")
    ap.add_argument("--check", action="store_true", help="exit 1 on any problem")
    args = ap.parse_args()

    errors: list[str] = []
    payload = collect(load_registry(), errors)
    write(payload)

    items = [e for es in payload.values() for e in es if "kind" not in e]
    linked = sum(1 for e in items if e["ids"])
    other = sum(1 for es in payload.values() for e in es if "kind" in e)
    pct = 100 * linked / len(items) if items else 100
    print(f"Wrote {OUT_PATH.relative_to(ROOT)}")
    print(f"  files: {len(payload)} · item lines: {len(items)} · sections/notes: {other}")
    print(f"  linked: {linked} ({pct:.1f}%) · problems: {len(errors)}")
    if errors and (args.stats or args.check):
        for e in errors:
            print(f"    {e}")
    if errors and args.check:
        print("Fix: add an alias in _data/recipe_tags.yml (preferred), a registry "
              "entry, or an `ingredient_ids:` pin in the recipe.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
