import math

from evals.retrieval_eval import (
    context_precision_at_k,
    context_recall,
    random_baseline_metrics,
    recall_at_k,
    reciprocal_rank,
)


def test_recall_at_k_hand_computed() -> None:
    # 2 of 4 relevant appear in top 5 -> 0.5
    ranked = ["r1", "n1", "n2", "r2", "n3", "r3"]
    relevant = {"r1", "r2", "r3", "r4"}
    assert math.isclose(recall_at_k(ranked, relevant, k=5), 2 / 4)
    assert math.isclose(recall_at_k(ranked, relevant, k=3), 1 / 4)
    assert recall_at_k(ranked, set(), k=5) == 0.0
    assert recall_at_k(ranked, relevant, k=0) == 0.0


def test_reciprocal_rank_hand_computed() -> None:
    relevant = {"r1", "r2"}
    assert reciprocal_rank(["r1", "n1", "r2"], relevant) == 1.0
    assert math.isclose(reciprocal_rank(["n1", "n2", "r2"], relevant), 1 / 3)
    assert reciprocal_rank(["n1", "n2", "n3"], relevant) == 0.0


def test_context_precision_at_k_hand_computed() -> None:
    # Positions: 1=r1 (P@1=1/1), 2=n1, 3=r2 (P@3=2/3), 4=n2, 5=n3
    # denom = min(|relevant|=4, k=5) = 4
    # CP@5 = (1.0 + 2/3) / 4 = 5/12
    ranked = ["r1", "n1", "r2", "n2", "n3"]
    relevant = {"r1", "r2", "r3", "r4"}
    assert math.isclose(context_precision_at_k(ranked, relevant, k=5), (1.0 + 2 / 3) / 4)

    # All relevant at top 3: (1/1 + 2/2 + 3/3) / 3 = 1.0
    assert math.isclose(
        context_precision_at_k(["r1", "r2", "r3", "n1", "n2"], {"r1", "r2", "r3"}, k=5),
        1.0,
    )
    assert context_precision_at_k(["n1", "n2"], {"r1"}, k=5) == 0.0


def test_context_recall_uses_real_top_k() -> None:
    ranked = ["r1", "n1", "r2", "r3", "r4"]
    relevant = {"r1", "r2", "r3", "r4"}
    # At k=3: r1, r2 hit -> 2/4 = 0.5
    assert math.isclose(context_recall(ranked, relevant, k=3), 0.5)
    # At k=5: all 4 hit -> 1.0
    assert math.isclose(context_recall(ranked, relevant, k=5), 1.0)


def test_random_baseline_expected_recall() -> None:
    # Pool of 20 items, 4 relevant -> expected Recall@5 = 5/20 = 0.25
    pool = [f"p{i}" for i in range(20)]
    rel = {"p0", "p1", "p2", "p3"}
    base = random_baseline_metrics(pool, rel, real_top_k=3, trials=2000, seed=7)
    assert abs(base["recall_at_5"] - 0.25) < 0.03
    assert abs(base["context_recall_at_top_k"] - 0.15) < 0.03
