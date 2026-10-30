def lineage_score(records):
    total = 0
    for record in records:
        ticks_alive = record.get("ticks_alive", 0)
        children = record.get("children", 0)
        recipes = record.get("recipes", 0)
        trades = record.get("trades", 0)
        total += ticks_alive + 100 * children + 50 * recipes + 50 * trades
    return int(total)
