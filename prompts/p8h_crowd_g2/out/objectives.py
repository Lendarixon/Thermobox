def objectives(record):
    ticks_alive = record.get("ticks_alive", 0)
    children = record.get("children", 0)
    recipes = record.get("recipes", 0)
    trades = record.get("trades", 0)
    peak_energy = record.get("peak_energy", 0.0)
    
    return [
        ("Survive 500 ticks", ticks_alive >= 500, f"{min(ticks_alive, 500)}/500"),
        ("Raise a child", children >= 1, f"{min(children, 1)}/1"),
        ("Discover a reaction", recipes >= 1, f"{min(recipes, 1)}/1"),
        ("Complete a trade", trades >= 1, f"{min(trades, 1)}/1"),
        ("Store 200 energy", peak_energy >= 200, f"{int(min(peak_energy, 200))}/200")
    ]
