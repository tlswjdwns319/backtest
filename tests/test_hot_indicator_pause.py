import pytest
from src.hot_indicator_pause import final


def test_rules():
    px, dep = [1.0, 2.0, 4.0, 2.0], [1, 1, 1, 1]
    hot, cool = [False, True, False, False], [False, False, False, True]
    assert final(px, dep, hot, cool, "R0", 0) == pytest.approx(2 + 1 + .5 + 1)
    assert final(px, dep, hot, cool, "R1", 0) == pytest.approx(2 + 2 * 2 / 4 + 1)
    assert final(px, dep, hot, cool, "R2", 0) == pytest.approx(2 + 3)
