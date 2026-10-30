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
