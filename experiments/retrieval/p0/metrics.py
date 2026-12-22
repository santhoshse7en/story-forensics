"""Rank metrics for the P0 pilot. A rank is 1-based; None means the partner was not retrieved."""


def recall_at(ranks, k):
    return sum(1 for r in ranks if r is not None and r <= k) / len(ranks)


def mrr(ranks):
    return sum(1.0 / r for r in ranks if r is not None) / len(ranks)


def summary(ranks):
    return {"n": len(ranks), "R@10": recall_at(ranks, 10), "R@50": recall_at(ranks, 50),
            "R@200": recall_at(ranks, 200), "MRR": mrr(ranks)}


if __name__ == "__main__":  # self-test: python metrics.py
    r = [1, 2, None, 60, 300]
    assert recall_at(r, 1) == 0.2 and recall_at(r, 10) == 0.4 and recall_at(r, 200) == 0.6
    assert abs(mrr(r) - (1 + 0.5 + 1 / 60 + 1 / 300) / 5) < 1e-12
    assert summary([None])["MRR"] == 0.0
    print("metrics self-test ok")
