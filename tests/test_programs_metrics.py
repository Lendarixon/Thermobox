"""Synthetic data tests for thermobox.programs.metrics."""
import math
import numpy as np
import pytest

from thermobox.programs.metrics import (
    FALLBACK_OPS,
    canonical_program,
    program_hash,
    to_program_list,
    distinct_canonical_hashes,
    canonical_hashes,
    diversity,
    program_diversity,
    diversity_metrics,
    program_length,
    program_lengths,
    length_distribution,
    instruction_usage_histogram,
    op_usage_histogram,
    shannon_entropy,
    op_shannon_entropy,
    extract_ngrams,
    ngram_frequencies,
    top_motifs,
    novelty_rate_over_time,
    new_hashes_per_window,
    shared_motif_share,
    lineage_shared_motifs,
    population_metrics,
    report_markdown,
)


def _make_program(op_codes: list[int], max_len: int = 32) -> np.ndarray:
    """Helper to build a (max_len, 4) program array with trailing NOPs."""
    prog = np.zeros((max_len, 4), dtype=np.int16)
    for i, code in enumerate(op_codes[:max_len]):
        prog[i, 0] = np.int16(code)
        prog[i, 1] = np.int16(i % 4)
        prog[i, 2] = np.int16((i + 1) % 4)
        prog[i, 3] = np.int16((i + 2) % 4)
    return prog


def test_empty_population():
    empty_list = []
    empty_arr = np.zeros((0, 32, 4), dtype=np.int16)

    for empty in (empty_list, empty_arr):
        assert diversity(empty) == 0.0
        assert program_diversity(empty) == 0.0
        assert distinct_canonical_hashes(empty) == set()
        assert canonical_hashes(empty) == []

        ld = length_distribution(empty)
        assert ld.mean == 0.0
        assert ld.min == 0
        assert ld.max == 0
        assert len(ld) == 0

        hist = instruction_usage_histogram(empty)
        assert hist.total_instructions == 0
        assert hist["MOVE"] == 0

        assert shannon_entropy(empty) == 0.0
        assert op_shannon_entropy(empty) == 0.0

        grams = ngram_frequencies(empty, n=2)
        assert len(grams) == 0

        motifs = top_motifs(empty, n_range=(2, 4))
        assert len(motifs) == 0

    # Empty report
    md = report_markdown([])
    assert "Total snapshots: 0" in md
    assert "No snapshot records available." in md


def test_canonical_hashes_and_diversity():
    move = FALLBACK_OPS["MOVE"]
    eat = FALLBACK_OPS["EAT"]

    # Two programs with same active instructions but different trailing lengths
    p1 = _make_program([move, eat], max_len=16)
    p2 = _make_program([move, eat], max_len=32)

    c1 = canonical_program(p1)
    c2 = canonical_program(p2)
    assert np.array_equal(c1, c2)
    assert program_hash(p1) == program_hash(p2)

    # Population of identical programs: diversity is 1 / N
    pop_identical = np.array([p1] * 10)
    assert len(distinct_canonical_hashes(pop_identical)) == 1
    assert diversity(pop_identical) == pytest.approx(0.1)

    # Population of all distinct programs
    ops = [FALLBACK_OPS["SET"], FALLBACK_OPS["ADD"], FALLBACK_OPS["SUB"], FALLBACK_OPS["MUL"], FALLBACK_OPS["MOVE"]]
    progs_distinct = [_make_program([op], max_len=32) for op in ops]
    pop_distinct = np.array(progs_distinct)
    assert len(distinct_canonical_hashes(pop_distinct)) == len(ops)
    assert diversity(pop_distinct) == pytest.approx(1.0)

    div_meta = diversity_metrics(pop_distinct)
    assert div_meta["total_count"] == len(ops)
    assert div_meta["distinct_count"] == len(ops)
    assert div_meta["diversity_ratio"] == 1.0


def test_length_distribution():
    ops = [FALLBACK_OPS["MOVE"], FALLBACK_OPS["REST"], FALLBACK_OPS["EAT"], FALLBACK_OPS["TAKE"]]
    p_len2 = _make_program(ops[:2])
    p_len3_a = _make_program(ops[:3])
    p_len3_b = _make_program(ops[:3])
    p_len4 = _make_program(ops[:4])

    pop = [p_len2, p_len3_a, p_len3_b, p_len4]

    assert program_length(p_len2) == 2
    assert program_length(p_len4) == 4
    assert np.array_equal(program_lengths(pop), np.array([2, 3, 3, 4]))

    dist = length_distribution(pop)
    # Check dict behavior
    assert dist[2] == 1
    assert dist[3] == 2
    assert dist[4] == 1
    assert dist[5] == 0

    # Check summary stats
    assert dist.mean == pytest.approx(3.0)
    assert dist.min == 2
    assert dist.max == 4
    assert dist.median == 3.0
    assert dist["mean"] == pytest.approx(3.0)
    assert dist["min"] == 2
    assert dist["max"] == 4

    # Dict items iteration
    total_counted = sum(count for _, count in dist.items())
    assert total_counted == 4


def test_instruction_usage_histogram():
    move = FALLBACK_OPS["MOVE"]
    eat = FALLBACK_OPS["EAT"]
    rest = FALLBACK_OPS["REST"]

    p1 = _make_program([move, eat, rest])
    p2 = _make_program([move, move, eat])
    pop = [p1, p2]

    hist = instruction_usage_histogram(pop)
    # Primary lookup by name
    assert hist["MOVE"] == 3
    assert hist["EAT"] == 2
    assert hist["REST"] == 1
    assert hist["UNKNOWN_OP"] == 0

    # Secondary lookup by op code
    assert hist[move] == 3
    assert hist[eat] == 2
    assert hist[rest] == 1

    # Frequencies and totals
    assert hist.total_instructions == 6
    assert hist.frequencies["MOVE"] == pytest.approx(3 / 6)
    assert hist.frequencies["EAT"] == pytest.approx(2 / 6)
    assert hist.frequencies["REST"] == pytest.approx(1 / 6)

    # op_usage_histogram alias
    hist_alias = op_usage_histogram(pop)
    assert hist_alias["MOVE"] == 3

    # Include NOP test
    hist_with_nop = instruction_usage_histogram(pop, include_nop=True)
    # Each program has 32 rows, active instructions: 3 + 3 = 6, trailing NOPs: 29 + 29 = 58
    assert hist_with_nop["NOP"] == 58
    assert hist_with_nop[0] == 58


def test_shannon_entropy():
    move = FALLBACK_OPS["MOVE"]
    eat = FALLBACK_OPS["EAT"]
    rest = FALLBACK_OPS["REST"]
    take = FALLBACK_OPS["TAKE"]

    # 1 op only: entropy is 0.0
    pop_single = [_make_program([move, move, move])]
    assert shannon_entropy(pop_single) == pytest.approx(0.0)

    # 2 ops equal (50% each): entropy is 1.0 bit
    pop_two = [_make_program([move, eat])]
    assert shannon_entropy(pop_two, base=2.0) == pytest.approx(1.0)

    # 4 ops equal (25% each): entropy is 2.0 bits
    pop_four = [_make_program([move, eat, rest, take])]
    assert shannon_entropy(pop_four, base=2.0) == pytest.approx(2.0)

    # Natural logarithm base e
    assert shannon_entropy(pop_two, base=math.e) == pytest.approx(math.log(2.0))


def test_ngram_frequencies():
    set_op = FALLBACK_OPS["SET"]
    add_op = FALLBACK_OPS["ADD"]
    sub_op = FALLBACK_OPS["SUB"]

    # Sequence: SET, ADD, SET, ADD, SUB
    p = _make_program([set_op, add_op, set_op, add_op, sub_op])

    # 2-grams: ('SET', 'ADD'): 2, ('ADD', 'SET'): 1, ('ADD', 'SUB'): 1
    freqs = ngram_frequencies([p], n=2)
    assert freqs[("SET", "ADD")] == 2
    assert freqs[("ADD", "SET")] == 1
    assert freqs[("ADD", "SUB")] == 1
    assert freqs[("SUB", "SET")] == 0

    # Lookup by integer op codes works via MotifCounter
    assert freqs[(set_op, add_op)] == 2
    assert freqs[(add_op, set_op)] == 1

    # 3-grams
    freqs3 = ngram_frequencies([p], n=3)
    assert freqs3[("SET", "ADD", "SET")] == 1
    assert freqs3[("ADD", "SET", "ADD")] == 1
    assert freqs3[("SET", "ADD", "SUB")] == 1

    # Normalized frequencies
    freqs_norm = ngram_frequencies([p], n=2, normalize=True)
    assert freqs_norm[("SET", "ADD")] == pytest.approx(2 / 4)
    assert freqs_norm[("ADD", "SET")] == pytest.approx(1 / 4)

    # Full instruction representation (op_only=False)
    ngrams_full = extract_ngrams(p, n=2, op_only=False, as_names=True)
    assert len(ngrams_full) == 4
    assert ngrams_full[0][0][0] == "SET"
    assert ngrams_full[0][1][0] == "ADD"


def test_top_motifs():
    sense = FALLBACK_OPS["SENSE_CELL"]
    move_grad = FALLBACK_OPS["MOVE_GRAD"]
    take = FALLBACK_OPS["TAKE"]
    eat = FALLBACK_OPS["EAT"]
    rest = FALLBACK_OPS["REST"]

    # 30 programs with convergent subroutine: SENSE_CELL -> MOVE_GRAD -> TAKE -> EAT
    forage_sub = [sense, move_grad, take, eat]
    progs = [_make_program(forage_sub) for _ in range(30)]

    # 10 random/different programs
    for _ in range(10):
        progs.append(_make_program([rest, rest, rest]))

    motifs = top_motifs(progs, n_range=(2, 4), top_k=5)
    assert len(motifs) <= 5

    # Check top motifs contains convergent subroutines
    top_tuples = [item[0] for item in motifs]
    assert ("SENSE_CELL", "MOVE_GRAD") in top_tuples
    assert ("MOVE_GRAD", "TAKE") in top_tuples
    assert ("TAKE", "EAT") in top_tuples

    # Check length-specific breakdown
    assert len(motifs.for_n(2)) > 0
    assert len(motifs.for_n(4)) > 0
    assert ("SENSE_CELL", "MOVE_GRAD", "TAKE", "EAT") in [m[0] for m in motifs.for_n(4)]


def test_novelty_rate_over_time():
    ops = [
        FALLBACK_OPS["MOVE"],
        FALLBACK_OPS["EAT"],
        FALLBACK_OPS["REST"],
        FALLBACK_OPS["TAKE"],
        FALLBACK_OPS["PUT"],
        FALLBACK_OPS["SET"],
        FALLBACK_OPS["ADD"],
        FALLBACK_OPS["SUB"],
    ]

    p1, p2, p3, p4, p5, p6, p7, p8 = [_make_program([op]) for op in ops]

    # Gen 0: 5 unique programs -> 5 new hashes
    # Gen 1: 4 from Gen 0 + 1 new (p6) -> 1 new hash
    # Gen 2: identical to Gen 1 -> 0 new hashes
    # Gen 3: 2 new programs (p7, p8) -> 2 new hashes
    history = [
        [p1, p2, p3, p4, p5],
        [p1, p2, p3, p4, p6],
        [p1, p2, p3, p4, p6],
        [p7, p8],
    ]

    new_counts = new_hashes_per_window(history, window=1)
    assert new_counts == [5, 1, 0, 2]

    rates = novelty_rate_over_time(history, window=1)
    assert len(rates) == 4

    # Test equality behavior of NoveltyPoint: matches both rate and count
    assert rates[0] == 5
    assert rates[0] == pytest.approx(1.0)
    assert rates[1] == 1
    assert rates[1] == pytest.approx(0.2)
    assert rates[2] == 0
    assert rates[2] == pytest.approx(0.0)
    assert rates[3] == 2
    assert rates[3] == pytest.approx(1.0)

    # Window = 2 grouping
    counts_w2 = new_hashes_per_window(history, window=2)
    # Window 0 (Gen 0 & 1): {p1..p5} + {p1..p4, p6} = 6 distinct new hashes
    # Window 1 (Gen 2 & 3): {p1..p4, p6} (all seen) + {p7, p8} (2 new) = 2 new hashes
    assert counts_w2 == [6, 2]


def test_shared_motif_share():
    move = FALLBACK_OPS["MOVE"]
    move_grad = FALLBACK_OPS["MOVE_GRAD"]
    take = FALLBACK_OPS["TAKE"]
    eat = FALLBACK_OPS["EAT"]
    rest = FALLBACK_OPS["REST"]
    set_op = FALLBACK_OPS["SET"]
    add_op = FALLBACK_OPS["ADD"]
    sub_op = FALLBACK_OPS["SUB"]
    mul_op = FALLBACK_OPS["MUL"]

    parent_a = _make_program([move, move_grad, take, eat])
    parent_b = _make_program([set_op, add_op, sub_op, mul_op])

    # 1. Exact clone: 100% shared motifs
    clone_child = _make_program([move, move_grad, take, eat])
    res_clone = shared_motif_share([parent_a], [clone_child], n=2)
    assert res_clone == pytest.approx(1.0)
    assert res_clone.shares == [1.0]

    # 2. Point mutation at end:
    # Child 2-grams: (MOVE, MOVE_GRAD), (MOVE_GRAD, TAKE), (TAKE, REST)
    # 2 of 3 present in parent -> share = 2/3
    mutated_child = _make_program([move, move_grad, take, rest])
    res_mut = shared_motif_share([parent_a], [mutated_child], n=2)
    assert res_mut == pytest.approx(2 / 3)

    # 3. Completely unrelated program: 0% shared
    unrelated_child = _make_program([set_op, add_op, sub_op, mul_op])
    res_unrel = shared_motif_share([parent_a], [unrelated_child], n=2)
    assert res_unrel == pytest.approx(0.0)

    # 4. Crossover child from parent_a and parent_b:
    # Child has [move, move_grad, sub_op, mul_op]
    # Child 2-grams: (MOVE, MOVE_GRAD) [from A], (MOVE_GRAD, SUB) [junction], (SUB, MUL) [from B]
    # 2 of 3 in parent union -> share = 2/3
    crossover_child = _make_program([move, move_grad, sub_op, mul_op])
    res_cross = shared_motif_share([[parent_a, parent_b]], [crossover_child], n=2)
    assert res_cross == pytest.approx(2 / 3)

    # 5. Lineage dict format
    pop = [parent_a, clone_child, mutated_child]
    # 0 is parent_a, 1 is clone of 0, 2 is child of 0
    lineage_map = {1: 0, 2: 0}
    res_lineage = shared_motif_share(pop, lineage=lineage_map, n=2)
    # (1.0 + 2/3) / 2 = 5/6
    assert res_lineage == pytest.approx((1.0 + (2 / 3)) / 2)

    # Alias check
    res_alias = lineage_shared_motifs([parent_a], [clone_child], n=2)
    assert res_alias == pytest.approx(1.0)


def test_population_metrics_summary():
    move = FALLBACK_OPS["MOVE"]
    eat = FALLBACK_OPS["EAT"]

    p1 = _make_program([move, eat])
    p2 = _make_program([move, move, eat])
    pop = [p1, p2]

    metrics = population_metrics(pop)
    assert metrics["n_programs"] == 2
    assert metrics["distinct_hashes"] == 2
    assert metrics["diversity"] == 1.0
    assert metrics["length_mean"] == pytest.approx(2.5)
    assert metrics["op_entropy"] > 0.0
    assert "instruction_histogram" in metrics
    assert "top_motifs" in metrics
    assert len(metrics["hashes"]) == 2


def test_report_markdown(tmp_path):
    history = [
        {
            "generation": 0,
            "tick": 100,
            "n_alive": 50,
            "diversity": 0.90,
            "novelty_rate": 1.0,
            "new_hashes": 45,
            "length_mean": 4.2,
            "op_entropy": 2.1,
            "top_motifs": [(("MOVE", "EAT"), 20), (("SENSE_CELL", "MOVE_GRAD"), 18)],
        },
        {
            "generation": 1,
            "tick": 200,
            "n_alive": 55,
            "diversity": 0.75,
            "novelty_rate": 0.2,
            "new_hashes": 8,
            "length_mean": 4.5,
            "op_entropy": 2.0,
            "top_motifs": [(("MOVE", "EAT"), 25), (("SENSE_CELL", "MOVE_GRAD"), 22)],
        },
    ]

    out_file = tmp_path / "test_report.md"
    md = report_markdown(history, path=out_file)

    assert "# Program Population Evolution Report" in md
    assert "Total snapshots: 2" in md
    assert "## Latest Snapshot Summary" in md
    assert "## Snapshot History" in md
    assert "## Top Motifs (Convergent Subroutines)" in md
    assert "generation" in md
    assert "diversity" in md
    assert "0.7500" in md

    assert out_file.exists()
    content = out_file.read_text(encoding="ascii")
    assert content == md

    # Also test passing raw program populations directly into report_markdown
    move = FALLBACK_OPS["MOVE"]
    eat = FALLBACK_OPS["EAT"]
    raw_history = [
        [_make_program([move])],
        [_make_program([move, eat])],
    ]
    raw_md = report_markdown(raw_history)
    assert "Total snapshots: 2" in raw_md
    assert "Snapshot History" in raw_md


def test_multiset_and_short_programs_motif_share():
    move = FALLBACK_OPS["MOVE"]
    eat = FALLBACK_OPS["EAT"]

    # Short program with length < n (length 1, n=2) -> should return 1.0 (conserved)
    p_short = _make_program([move])
    res_short = shared_motif_share([p_short], [p_short], n=2)
    assert res_short == 1.0

    # Multiset test:
    # Parent has (MOVE, EAT) once
    # Child has (MOVE, EAT) twice
    # Set-based: 100% shared
    # Multiset-based: min(2, 1) / 2 = 50% shared
    p_par = _make_program([move, eat])
    p_child = _make_program([move, eat, move, eat])

    res_set = shared_motif_share([p_par], [p_child], n=2, multiset=False)
    # Child 2-grams: (MOVE, EAT), (EAT, MOVE)
    # in parent: only (MOVE, EAT) -> 1 of 2 distinct = 0.5
    assert res_set == pytest.approx(0.5)

    res_multi = shared_motif_share([p_par], [p_child], n=2, multiset=True)
    # Child has 3 2-grams: (MOVE, EAT), (EAT, MOVE), (MOVE, EAT)
    # Parent has 1 2-gram: (MOVE, EAT)
    # Inherited: 1 / 3
    assert res_multi == pytest.approx(1 / 3)


def test_various_input_shapes_and_codes():
    move = FALLBACK_OPS["MOVE"]
    p = _make_program([move, move])
    # 2D input (single program)
    div_single = diversity(p)
    assert div_single == 1.0

    # 3D array input (N, L, 4)
    arr_3d = np.stack([p, p, p], axis=0)
    assert diversity(arr_3d) == pytest.approx(1 / 3)

    # op_only=False and as_names=False in top_motifs
    motifs_raw = top_motifs(arr_3d, n_range=2, op_only=False, as_names=False)
    assert len(motifs_raw) > 0
    first_gram = motifs_raw[0][0]
    assert isinstance(first_gram[0], tuple)
    assert first_gram[0][0] == move

