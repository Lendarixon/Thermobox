"""Build tasks.json for crowd group 1 (UI text formatters). Run: python make_tasks.py > tasks.json"""
import json

FORMULA_PROMPT = r'''Write a Python function `formula_name(atoms, symbols)` that returns the chemical formula string of a molecule.

Inputs:
- `atoms`: a list (or tuple) of non-negative integers; each integer is an element index of one atom in the molecule.
- `symbols`: a list of element symbol strings; `symbols[k]` is the symbol of element index k.

Rules (follow exactly):
1. Count atoms per element index.
2. Symbol of an index k: `symbols[k]` if 0 <= k < len(symbols), otherwise the string "X" + str(k) (for example index 12 with 9 symbols -> "X12").
3. Hill order: if the molecule contains carbon (symbol exactly "C"), write C first, then H (symbol exactly "H") if present, then all other symbols in alphabetical (Python string sort) order. If there is no carbon, write ALL symbols (including H) in alphabetical order.
4. Each symbol is followed by its count only when the count is greater than 1 (H2O, not H2O1).
5. If two different indices map to the same symbol string, merge their counts.
6. Empty `atoms` returns "?".
Use only the Python standard library.

Examples: formula_name([1, 0, 0, 0, 0], ["H", "C", "N", "O"]) == "CH4";
formula_name([0, 3, 0], ["H", "C", "N", "O"]) == "H2O";
formula_name([3, 3], ["H", "C", "N", "O"]) == "O2";
formula_name([2, 0, 1], ["H", "C", "N", "O"]) == "CHN".
'''

FORMULA_TEST = r'''
from cand import formula_name
S = ["H", "C", "N", "O", "F", "Si", "P", "S", "Cl"]

def test_methane():
    assert formula_name([1, 0, 0, 0, 0], S) == "CH4"

def test_water_no_carbon_alpha():
    assert formula_name([0, 3, 0], S) == "H2O"

def test_dioxygen():
    assert formula_name([3, 3], S) == "O2"

def test_single_atom():
    assert formula_name([5], S) == "Si"

def test_hill_carbon_first_then_h_then_alpha():
    # C2 H6 O1 -> C2H6O ; plus N and Cl
    atoms = [1, 1, 0, 0, 0, 0, 0, 0, 3, 2, 8]
    assert formula_name(atoms, S) == "C2H6ClNO"

def test_no_carbon_h_sorted_alphabetically():
    # HCl and NH3: alphabetical order puts Cl before H, H before N
    assert formula_name([0, 8], S) == "ClH"
    assert formula_name([2, 0, 0, 0], S) == "H3N"

def test_empty():
    assert formula_name([], S) == "?"

def test_unknown_index():
    assert formula_name([12, 12, 0], S) == "HX12" or formula_name([12, 12, 0], S) == "HX122"

def test_unknown_index_exact():
    assert formula_name([12, 0], S) == "HX12"

def test_tuple_input_and_order_independent():
    assert formula_name((3, 1, 3), S) == formula_name([1, 3, 3], S) == "CO2"

def test_duplicate_symbols_merge():
    assert formula_name([0, 1], ["A", "A"]) == "A2"

def test_no_count_one():
    assert formula_name([1, 2], S) == "CN"
'''

KNOW_PROMPT = r'''Write a Python function `knowledge_line(slot, width, compound_name)` that turns one memory slot of a game agent into one readable English line.

Inputs:
- `slot`: dict with keys: "kind" (str), "subject" (int), "value" (list of 3 floats), "conf_eff" (float 0..1),
  "age_ticks" (int >= 0), "src" (int; negative means the agent saw it itself), "hops" (int >= 0).
- `width`: int, map width; a cell index c means x = c % width, y = c // width.
- `compound_name`: a function taking an int compound id and returning its display name (str).

The line is BODY + " - " + PROVENANCE.

BODY by slot["kind"] (v = slot["value"], s = slot["subject"]):
- "place": x, y from s. If int(v[0]) == -1 the thing is "Plants"; if int(v[0]) == -2 it is "Grazers"; otherwise "Matter".
  BODY = f"{thing} at ({x},{y}): {v[1]:.1f}"
- "prop": names = ["energy yield", "toxicity", "nutrition", "density", "hardness", "stability", "threshold", "retention", "power", "defense"];
  p = int(v[0]); prop = names[p] if 0 <= p < len(names) else f"property {p}".
  BODY = f"{compound_name(s)} {prop}: {v[1]:.2f}"
- "price": BODY = f"{compound_name(s)} traded for {compound_name(int(v[0]))} at {v[1]:.2f}"
- "recipe": BODY = f"Recipe {int(v[0])} makes {compound_name(s)} (dG {v[1]:+.1f}, cost {v[2]:.1f})"
- "trust": BODY = f"Agent #{s} trust {v[0]:+.2f}"
- "danger": BODY = f"Danger {v[0]:.2f} from #{s}"
- "class": BODY = f"Class {s}: {v[0]:.2f}"
- any other kind (for example "episode"): BODY = f"{kind} {s}" where kind is slot["kind"].

PROVENANCE:
- who = "seen" if src < 0, else f"heard from #{src}"; if src >= 0 and hops > 1 append f" ({hops} hops)".
- PROVENANCE = f"{who}, {age} ticks ago, {pct}% sure" where age = slot["age_ticks"] and
  pct = int(round(100 * conf)) with conf clamped to [0, 1] first.
Use only the Python standard library. Do not print.

Example: knowledge_line({"kind": "place", "subject": 50, "value": [-1, 1.74, 0], "conf_eff": 0.926, "age_ticks": 5, "src": -1, "hops": 0}, 48, str)
== "Plants at (2,1): 1.7 - seen, 5 ticks ago, 93% sure"
'''

KNOW_TEST = r'''
from cand import knowledge_line
N = lambda c: "C%d" % c

def sl(kind, subject, value, conf=0.5, age=3, src=-1, hops=0):
    return {"kind": kind, "subject": subject, "value": value, "conf_eff": conf, "age_ticks": age, "src": src, "hops": hops}

def test_place_example():
    assert knowledge_line(sl("place", 50, [-1, 1.74, 0], 0.926, 5), 48, str) == "Plants at (2,1): 1.7 - seen, 5 ticks ago, 93% sure"

def test_place_grazers_and_matter():
    assert knowledge_line(sl("place", 0, [-2, 0.0, 0]), 10, N).startswith("Grazers at (0,0): 0.0 - ")
    assert knowledge_line(sl("place", 23, [4, 2.25, 0]), 10, N).startswith("Matter at (3,2): 2.2")

def test_prop_known_and_unknown_index():
    assert knowledge_line(sl("prop", 21, [0, 3.5, 0]), 48, N).startswith("C21 energy yield: 3.50 - ")
    assert knowledge_line(sl("prop", 21, [12, 1.0, 0]), 48, N).startswith("C21 property 12: 1.00 - ")

def test_price():
    assert knowledge_line(sl("price", 4, [7, 0.5, 0]), 48, N).startswith("C4 traded for C7 at 0.50 - ")

def test_recipe_signs():
    assert knowledge_line(sl("recipe", 9, [3, -2.04, 1.0]), 48, N).startswith("Recipe 3 makes C9 (dG -2.0, cost 1.0) - ")
    assert knowledge_line(sl("recipe", 9, [3, 2.0, 0.0]), 48, N).startswith("Recipe 3 makes C9 (dG +2.0, cost 0.0)")

def test_trust_danger_class_other():
    assert knowledge_line(sl("trust", 17, [0.25, 0, 0]), 48, N).startswith("Agent #17 trust +0.25 - ")
    assert knowledge_line(sl("danger", 17, [0.5, 0, 0]), 48, N).startswith("Danger 0.50 from #17 - ")
    assert knowledge_line(sl("class", 5, [1.5, 0, 0]), 48, N).startswith("Class 5: 1.50 - ")
    assert knowledge_line(sl("episode", 5, [0, 0, 0]), 48, N).startswith("episode 5 - ")

def test_provenance_heard_and_hops():
    assert knowledge_line(sl("trust", 1, [0, 0, 0], 0.5, 10, 42, 1), 48, N).endswith(" - heard from #42, 10 ticks ago, 50% sure")
    assert knowledge_line(sl("trust", 1, [0, 0, 0], 0.5, 10, 42, 3), 48, N).endswith(" - heard from #42 (3 hops), 10 ticks ago, 50% sure")

def test_seen_ignores_hops():
    assert knowledge_line(sl("trust", 1, [0, 0, 0], 0.5, 0, -1, 4), 48, N).endswith(" - seen, 0 ticks ago, 50% sure")

def test_conf_clamped_and_rounded():
    assert knowledge_line(sl("trust", 1, [0, 0, 0], 1.7, 0), 48, N).endswith("100% sure")
    assert knowledge_line(sl("trust", 1, [0, 0, 0], -0.2, 0), 48, N).endswith(" 0% sure")
    assert knowledge_line(sl("trust", 1, [0, 0, 0], 0.125, 0), 48, N).endswith(" 12% sure") or knowledge_line(sl("trust", 1, [0, 0, 0], 0.125, 0), 48, N).endswith(" 13% sure")
'''

tasks = [
    dict(name="formula_name", prompt=FORMULA_PROMPT, test=FORMULA_TEST, target="prompts/p8h_crowd_g1/out/formula_name.py"),
    dict(name="knowledge_line", prompt=KNOW_PROMPT, test=KNOW_TEST, target="prompts/p8h_crowd_g1/out/knowledge_line.py"),
]
print(json.dumps(dict(tasks=tasks), indent=1))
