"""Readable English names for chemistry and memory, from the player's view only.

formula_name and knowledge_line are verbatim copies of the accepted crowd
helpers (prompts/p8h_crowd_g1/out/); compound_label builds on formula_name.
"""
from __future__ import annotations


def formula_name(atoms, symbols):
    if not atoms:
        return "?"

    # Count atoms per element index
    atom_count = {}
    for atom in atoms:
        if atom < len(symbols):
            symbol = symbols[atom]
        else:
            symbol = "X" + str(atom)

        atom_count[symbol] = atom_count.get(symbol, 0) + 1

    # Determine order based on Hill order rules
    if "C" in atom_count:
        # C comes first
        ordered_symbols = ["C"]
        # Then H if present
        if "H" in atom_count:
            ordered_symbols.append("H")
        # Then all other elements in alphabetical order
        remaining = [s for s in atom_count.keys() if s not in ["C", "H"]]
        ordered_symbols.extend(sorted(remaining))
    else:
        # No carbon, so sort all elements alphabetically
        ordered_symbols = sorted(atom_count.keys())

    # Build the formula string
    result = []
    for symbol in ordered_symbols:
        count = atom_count[symbol]
        if count == 1:
            result.append(symbol)
        else:
            result.append(f"{symbol}{count}")

    return "".join(result)


def knowledge_line(slot, width, compound_name):
    kind = slot["kind"]
    subject = slot["subject"]
    value = slot["value"]
    conf_eff = slot["conf_eff"]
    age_ticks = slot["age_ticks"]
    src = slot["src"]
    hops = slot["hops"]

    # Clamp confidence to [0, 1] and convert to percentage
    conf_pct = int(round(100 * max(0, min(1, conf_eff))))

    # PROVENANCE
    who = "seen" if src < 0 else f"heard from #{src}"
    if src >= 0 and hops > 1:
        who += f" ({hops} hops)"
    provenance = f"{who}, {age_ticks} ticks ago, {conf_pct}% sure"

    # BODY
    if kind == "place":
        x = subject % width
        y = subject // width
        thing = "Plants" if int(value[0]) == -1 else "Grazers" if int(value[0]) == -2 else "Matter"
        body = f"{thing} at ({x},{y}): {value[1]:.1f}"
    elif kind == "prop":
        names = ["energy yield", "toxicity", "nutrition", "density", "hardness", "stability", "threshold", "retention", "power", "defense"]
        p = int(value[0])
        prop = names[p] if 0 <= p < len(names) else f"property {p}"
        body = f"{compound_name(subject)} {prop}: {value[1]:.2f}"
    elif kind == "price":
        body = f"{compound_name(subject)} traded for {compound_name(int(value[0]))} at {value[1]:.2f}"
    elif kind == "recipe":
        body = f"Recipe {int(value[0])} makes {compound_name(subject)} (dG {value[1]:+.1f}, cost {value[2]:.1f})"
    elif kind == "trust":
        body = f"Agent #{subject} trust {value[0]:+.2f}"
    elif kind == "danger":
        body = f"Danger {value[0]:.2f} from #{subject}"
    elif kind == "class":
        body = f"Class {subject}: {value[0]:.2f}"
    else:
        body = f"{kind} {subject}"

    return f"{body} - {provenance}"


def _element_letters(chem):
    """Element symbols from real chemistry, else letters A..Z by index."""
    syms = list(getattr(chem, "element_symbols", None) or [])
    n = int(chem.n_elements)
    if len(syms) >= n and all(isinstance(s, str) and s for s in syms[:n]):
        return [str(s) for s in syms[:n]]
    return [chr(ord("A") + i) for i in range(n)]


def compound_label(chem, cid) -> str:
    """Readable name for a compound id: formula, isomer-suffixed if shared.

    Elements (cid < n_elements) show their bare element symbol.
    """
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        return "unknown"
    n = int(chem.n_elements)
    if cid < 0 or cid >= int(chem.n_compounds):
        return "Compound %d" % cid
    symbols = _element_letters(chem)
    if cid < n:
        return symbols[cid]
    try:
        atoms, _bonds = chem.graph(cid)
    except (ValueError, TypeError):
        return "Compound %d" % cid
    formula = formula_name(list(atoms), symbols)
    peers = []
    for other in range(int(chem.n_compounds)):
        try:
            ao, _bo = chem.graph(other)
        except (ValueError, TypeError):
            continue
        if formula_name(list(ao), symbols) == formula:
            peers.append(other)
    if len(peers) > 1:
        return "%s#%d" % (formula, peers.index(cid) + 1)
    return formula


# Accepted crowd function (prompts/p8h_crowd_g3, Qwen3-4B 16/16 copies passed).
def body_lines(body, birth, symbols):
    if not body or not birth or len(body) != len(birth):
        return ["(no body)"]
    
    n = len(body)
    required_indices = [k for k in range(n) if birth[k] > 0]
    
    if not required_indices:
        return ["(no body)"]
    
    # Compute ratios and find the limiting index
    ratios = [(body[k] / birth[k], k) for k in required_indices]
    limiting_ratio, limiting_index = min(ratios, key=lambda x: (x[0], x[1]))
    
    # Build the output list
    result = []
    for k in required_indices:
        ratio = body[k] / birth[k]
        n_full = min(10, int(5 * ratio + 0.5))
        bar = "#" * n_full + "." * (10 - n_full)
        line = f"{symbols[k]:<2} {bar} {ratio:4.2f}"
        if k == limiting_index:
            line += "  <- limiting"
        result.append(line)
    
    return result
