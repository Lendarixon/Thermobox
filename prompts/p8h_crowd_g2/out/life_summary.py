def life_summary(record):
    generation = record.get("generation", 1)
    ticks_alive = record.get("ticks_alive", 0)
    children = record.get("children", 0)
    recipes = record.get("recipes", 0)
    trades = record.get("trades", 0)
    meals = record.get("meals", 0)
    peak_energy = record.get("peak_energy", 0.0)
    energy = record.get("energy", 0.0)
    cause = record.get("cause", "")
    
    lines = [
        f"Generation {generation}: lived {ticks_alive} ticks",
        f"Children {children}, reactions {recipes}, trades {trades}, meals {meals}",
        f"Peak energy {peak_energy:.0f}",
        "Ended by" if cause else "Still alive"
    ]
    
    if cause:
        lines[3] = f"Ended by {cause}"
    
    return lines
