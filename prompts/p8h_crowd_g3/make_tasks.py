"""Crowd group 3: body panel text. Run: python make_tasks.py > tasks.json"""
import json
PROMPT = r'''Write a Python function `body_lines(body, birth, symbols)` for a game UI.

Inputs: `body` and `birth` are lists of non-negative floats of the same length n (element amounts the organism holds,
and the amounts one birth unit needs); `symbols` is a list of n element symbol strings.

Rules:
1. Consider only indices k where birth[k] > 0 ("required elements"), in index order.
2. For each required k compute ratio = body[k] / birth[k].
3. The limiting element is the required index with the smallest ratio; ties -> the smallest index.
4. Return a list of strings, one per required element, in index order:
   f"{symbols[k]:<2} {bar} {ratio:4.2f}" + ("  <- limiting" if k is the limiting index else "")
   where bar is a string of exactly 10 characters: "#" repeated n_full times then "." for the rest, with
   n_full = min(10, int(5 * ratio + 0.5)) (ratio 2.0 or more fills the bar; one birth unit is half the bar).
5. If there is no required element, return ["(no body)"].
Use only the standard library. Example: body_lines([1.0, 0.5], [1.0, 1.0], ["C", "P"]) ==
["C  #####..... 1.00", "P  ###....... 0.50  <- limiting"]
'''
TEST = r'''
from cand import body_lines

def test_example():
    assert body_lines([1.0, 0.5], [1.0, 1.0], ["C", "P"]) == ["C  #####..... 1.00", "P  ###....... 0.50  <- limiting"]

def test_skip_not_required_and_full_bar():
    out = body_lines([3.0, 9.0, 2.0], [1.0, 0.0, 1.0], ["H", "F", "O"])
    assert out == ["H  ########## 3.00", "O  ########## 2.00  <- limiting"]

def test_tie_smallest_index():
    out = body_lines([0.5, 0.5], [1.0, 1.0], ["N", "S"])
    assert out[0].endswith("<- limiting") and not out[1].endswith("<- limiting")

def test_zero_body():
    out = body_lines([0.0, 1.0], [2.0, 1.0], ["C", "Si"])
    assert out[0] == "C  .......... 0.00  <- limiting"

def test_no_required():
    assert body_lines([1.0], [0.0], ["F"]) == ["(no body)"]
'''
print(json.dumps(dict(tasks=[dict(name="body_lines", prompt=PROMPT, test=TEST, target="prompts/p8h_crowd_g3/out/body_lines.py")]), indent=1))
