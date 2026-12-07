from datetime import date

import pytest

from src import etf_lookthrough as e


def row(ticker, weight, name="X", kind="Equity"):
    return {"Ticker": ticker, "Weight": str(weight), "Name": name, "Asset Class": kind}


def test_parse_merges_share_classes_and_separates_cash():
    w, _, other = e.parse([row("GOOGL", 30), row("GOOG", 20), row("BRK B", 49), row("-", 1, kind="Cash")])
    assert w == {"GOOG": 50, "BRK.B": 49}
    assert other == 1


def test_parse_rejects_partial_data():
    with pytest.raises(ValueError):
        e.parse([row("AAPL", 40)])


def test_combine_totals_100():
    funds = {t: ({"AAPL": 99.0}, {"AAPL": "Apple"}, 1.0, date(2026, 1, 2)) for t in e.MIX}
    rows, other = e.combine(funds)
    assert rows[0]["weight"] + other == pytest.approx(100)


def test_validate_rejects_stale_data():
    funds = {t: ({"AAPL": 100.0}, {}, 0.0, date(2026, 1, 2)) for t in e.SOURCES}
    with pytest.raises(ValueError):
        e.validate(funds, date(2026, 2, 1))


def test_clean_strips_formula_and_markup():
    assert e.clean("=A|<b>[x]") == "Abx"
