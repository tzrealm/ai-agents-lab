import pytest

from stats import mean


def test_mean_of_three_numbers():
    assert mean([1.0, 2.0, 3.0]) == 2.0


def test_mean_of_one_number():
    assert mean([5.0]) == 5.0


def test_mean_of_empty_list_raises():
    with pytest.raises(ValueError):
        mean([])
