"""Build tasks.json for crowd group 2 (goals and life summary). Run: python make_tasks.py > tasks.json"""
import json

REC = '''A life record is a dict with these keys (all present, all non-negative):
"ticks_alive" (int), "children" (int), "recipes" (int, distinct reactions discovered), "trades" (int, completed
barter exchanges), "meals" (int), "peak_energy" (float), "energy" (float, current), "generation" (int >= 1),
"cause" (str; "" while alive, otherwise a description of what ended the life).'''

OBJ_PROMPT = r'''Write a Python function `objectives(record)` for a survival game.

''' + REC + r'''

Return a list of exactly 5 tuples `(name, done, progress)` in this order:
1. name "Survive 500 ticks": done = ticks_alive >= 500; progress = f"{min(ticks_alive, 500)}/500"
2. name "Raise a child": done = children >= 1; progress = f"{min(children, 1)}/1"
3. name "Discover a reaction": done = recipes >= 1; progress = f"{min(recipes, 1)}/1"
4. name "Complete a trade": done = trades >= 1; progress = f"{min(trades, 1)}/1"
5. name "Store 200 energy": done = peak_energy >= 200; progress = f"{int(min(peak_energy, 200))}/200"
`done` must be a Python bool. Missing keys are treated as 0 (numbers) or "" (cause). Use only the standard library.
Example: objectives({"ticks_alive": 10, "children": 0, "recipes": 2, "trades": 0, "meals": 3, "peak_energy": 99.6,
"energy": 50.0, "generation": 1, "cause": ""})[2] == ("Discover a reaction", True, "1/1")
'''

OBJ_TEST = r'''
from cand import objectives
R = dict(ticks_alive=10, children=0, recipes=2, trades=0, meals=3, peak_energy=99.6, energy=50.0, generation=1, cause="")

def test_shape_and_order():
    out = objectives(R)
    assert [o[0] for o in out] == ["Survive 500 ticks", "Raise a child", "Discover a reaction", "Complete a trade", "Store 200 energy"]
    assert all(isinstance(o[1], bool) for o in out)

def test_values():
    out = objectives(R)
    assert out[0] == ("Survive 500 ticks", False, "10/500")
    assert out[1] == ("Raise a child", False, "0/1")
    assert out[2] == ("Discover a reaction", True, "1/1")
    assert out[3] == ("Complete a trade", False, "0/1")
    assert out[4] == ("Store 200 energy", False, "99/200")

def test_caps():
    r = dict(R, ticks_alive=900, children=4, trades=7, peak_energy=1234.5)
    out = objectives(r)
    assert out[0] == ("Survive 500 ticks", True, "500/500")
    assert out[1] == ("Raise a child", True, "1/1")
    assert out[3] == ("Complete a trade", True, "1/1")
    assert out[4] == ("Store 200 energy", True, "200/200")

def test_boundaries():
    out = objectives(dict(R, ticks_alive=500, peak_energy=200.0))
    assert out[0][1] is True and out[4][1] is True

def test_missing_keys():
    out = objectives({})
    assert out[0] == ("Survive 500 ticks", False, "0/500")
    assert out[4] == ("Store 200 energy", False, "0/200")
'''

SUM_PROMPT = r'''Write two Python functions for a survival game.

''' + REC + r'''

1. `life_summary(record)` returns a list of strings, exactly these lines in this order:
   - f"Generation {generation}: lived {ticks_alive} ticks"
   - f"Children {children}, reactions {recipes}, trades {trades}, meals {meals}"
   - f"Peak energy {peak_energy:.0f}"
   - if cause is a non-empty string: f"Ended by {cause}"; if cause is empty: "Still alive"
   Missing keys are treated as 0 (numbers), 1 for generation, "" for cause.

2. `lineage_score(records)` takes a list of life records (one per generation) and returns an int:
   the sum over records of ticks_alive + 100*children + 50*recipes + 50*trades, using 0 for missing keys.
   An empty list returns 0. The result must be a Python int (use int() on the total).
Use only the standard library.
'''

SUM_TEST = r'''
from cand import life_summary, lineage_score
R = dict(ticks_alive=321, children=2, recipes=1, trades=3, meals=40, peak_energy=245.6, energy=10.0, generation=3, cause="")

def test_summary_alive():
    assert life_summary(R) == ["Generation 3: lived 321 ticks", "Children 2, reactions 1, trades 3, meals 40",
                               "Peak energy 246", "Still alive"]

def test_summary_dead():
    out = life_summary(dict(R, cause="deficiency of P"))
    assert out[-1] == "Ended by deficiency of P"
    assert len(out) == 4

def test_summary_missing():
    assert life_summary({}) == ["Generation 1: lived 0 ticks", "Children 0, reactions 0, trades 0, meals 0",
                                "Peak energy 0", "Still alive"]

def test_score():
    assert lineage_score([R]) == 321 + 200 + 50 + 150
    assert lineage_score([R, dict(ticks_alive=10)]) == 321 + 200 + 50 + 150 + 10
    assert lineage_score([]) == 0
    assert isinstance(lineage_score([dict(ticks_alive=1.0)]), int)
'''

# Round 2 (reconfiguration after 0/8 on the two-function task): one function per task.
SUM1_PROMPT = (SUM_PROMPT.split("2. `lineage_score")[0].replace("Write two Python functions", "Write one Python function")
               + "Use only the standard library.\n")
SCORE_PROMPT = ("Write a Python function `lineage_score(records)` for a survival game.\n\n" + REC + "\n\n"
                "`records` is a list of such dicts (one per generation). Return a Python int: the sum over records of "
                "ticks_alive + 100*children + 50*recipes + 50*trades, using 0 for any missing key. An empty list "
                "returns 0. Wrap the final total in int(). Use only the standard library.\n")
_head, _score = SUM_TEST.split("def test_score")
SUM1_TEST = _head.replace("from cand import life_summary, lineage_score", "from cand import life_summary")
SCORE_TEST = ("from cand import lineage_score\n"
              "R = dict(ticks_alive=321, children=2, recipes=1, trades=3, meals=40, peak_energy=245.6, energy=10.0, "
              "generation=3, cause='')\n\ndef test_score" + _score)
tasks = [
    dict(name="life_summary", prompt=SUM1_PROMPT, test=SUM1_TEST, target="prompts/p8h_crowd_g2/out/life_summary.py"),
    dict(name="lineage_score", prompt=SCORE_PROMPT, test=SCORE_TEST, target="prompts/p8h_crowd_g2/out/lineage_score.py"),
]
print(json.dumps(dict(tasks=tasks), indent=1))
