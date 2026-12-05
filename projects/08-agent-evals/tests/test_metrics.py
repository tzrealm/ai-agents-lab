import pytest

from metrics import pass_at_k, pass_hat_k, percentile


def test_pass_at_1_equals_success_rate() -> None:
    assert pass_at_k(10, 7, 1) == pytest.approx(0.7)
    assert pass_hat_k(10, 7, 1) == pytest.approx(0.7)


def test_pass_at_k_known_values() -> None:
    # n=5, c=2, k=3: 1 - C(3,3)/C(5,3) = 1 - 1/10
    assert pass_at_k(5, 2, 3) == pytest.approx(0.9)
    # n=5, c=4, k=3: C(4,3)/C(5,3) = 4/10
    assert pass_hat_k(5, 4, 3) == pytest.approx(0.4)


def test_edges() -> None:
    assert pass_at_k(5, 0, 3) == 0.0
    assert pass_at_k(5, 3, 3) == 1.0  # n - c < k: any 3 trials include a success
    assert pass_hat_k(5, 5, 5) == 1.0
    assert pass_hat_k(5, 4, 5) == 0.0


def test_pass_at_k_grows_and_pass_hat_k_shrinks_with_k() -> None:
    at = [pass_at_k(10, 6, k) for k in range(1, 6)]
    hat = [pass_hat_k(10, 6, k) for k in range(1, 6)]
    assert at == sorted(at)
    assert hat == sorted(hat, reverse=True)
    assert all(h <= a for h, a in zip(hat, at))


def test_invalid_arguments() -> None:
    with pytest.raises(ValueError):
        pass_at_k(3, 4, 1)
    with pytest.raises(ValueError):
        pass_hat_k(3, 1, 4)


def test_percentile() -> None:
    assert percentile([3.0, 1.0, 2.0, 4.0], 50) == 2.0
    assert percentile([3.0, 1.0, 2.0, 4.0], 95) == 4.0
    assert percentile([], 50) == 0.0
