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
