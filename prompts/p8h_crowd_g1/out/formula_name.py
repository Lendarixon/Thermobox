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
