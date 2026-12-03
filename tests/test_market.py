import pytest

from osrs_agent.market import flip_margin, ge_tax, roi


@pytest.mark.parametrize("sell,name,expected", [
    (49, "Abyssal whip", 0),                 # under 50 gp: no tax
    (50, "Abyssal whip", 1),                 # 50*2//100 = 1
    (1000, "Abyssal whip", 20),              # 1000*2//100 = 20
    (300_000_000, "Abyssal whip", 5_000_000),  # 6,000,000 capped at 5,000,000
    (11_500_000, "Old school bond", 0),      # exempt
    (90, "Lobster", 0),                      # exempt
])
def test_ge_tax(sell, name, expected):
    assert ge_tax(sell, name) == expected


def test_flip_margin_and_roi():
    # buy 1000, sell 2000: tax 2000*2//100 = 40, margin 2000-1000-40 = 960
    assert flip_margin(1000, 2000, "Abyssal whip") == {
        "buy": 1000, "sell": 2000, "tax": 40, "margin": 960}
    # roi 960/1000*100 = 96.0
    assert roi(1000, 2000, "Abyssal whip") == 96.0
