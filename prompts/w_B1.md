Task B1 (part {PART} of 3): register of numeric conventions. Read-only on code; write ONLY docs/CONVENTIONS.md (append your part under the heading "## Part {PART}"; do not touch other parts).

Project rule: everything must follow from one consistent physical/chemical system (energy, mass, chemistry as graphs). Hand-tuned numbers that are not derived from it are "conventions" to be replaced.

Scope by part (read with targeted line ranges, never the whole sim.py at once):
- Part 1: thermobox/sim.py, the agent decider (the function that builds the utility matrix `u = np.full((n, N_ACTIONS), -30.0)` near lines 740-1000).
- Part 2: thermobox/sim.py, action resolution, metabolism, births, deaths, spoilage (search for `_resolve`, `metab`, `_die`, `_spoil`).
- Part 3: thermobox/ecology.py and thermobox/world_*.py (one table per file).

For every numeric literal that affects behaviour (skip array shapes, indices, 0/1 used as identity), one table row:
| file:line | literal | expression (short) | what it controls | class | why |
class: D = derivable from energy/mass/chemistry already in the model (say from what); P = world parameter / data (map size, element count, seed-like data); C = convention to replace (behavioural rule picked by hand).
At the end of your part: counts per class and the 5 C-rows that most likely shape survival/starvation (justify from the code, no guesses about runs).
Do not run the simulation. Do not invent line numbers: every row must be a line you actually read. Answer in at most 10 lines.

TOOLS: you have file read/search/edit tools only. Do NOT run any shell or terminal command (they are denied and end your run). docs/CONVENTIONS.md already exists: read it, then append your part to it with the edit tool.
