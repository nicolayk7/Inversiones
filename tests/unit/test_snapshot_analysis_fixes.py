"""Deterministic analysis fixes in scripts/generate_finviz_snapshot_site.py (2026-12-16):

- a negative multiple (EV/EBITDA over negative EBITDA) no longer reads as "más barato", and is kept
  out of the sector median it is compared against;
- the sales growth note compares like with like (trailing 4 quarters vs. the 4 before, or two full
  fiscal years), instead of TTM vs. the last fiscal year, which overlap.

Pure functions only — no network, no files."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import generate_finviz_snapshot_site as gen  # noqa: E402

_EV_EBITDA = "Enterprise Value to EBITDA"
_ROE = "Return on Equity (ttm)"


# -- _read_comparison ------------------------------------------------------------------------------

def test_negative_multiple_is_not_cheap():
    read = gen._read_comparison(-1.58, 18.83, "lower_is_cheaper")  # IBKR, 2026-12-16
    assert read.startswith("no comparable")
    # Must not contain the phrases docs/js/logic.js scores as +1/-1.
    for phrase in ("más barato", "más caro", "por encima", "por debajo"):
        assert phrase not in read


def test_zero_multiple_is_not_cheap_either():
    assert gen._read_comparison(0.0, 18.83, "lower_is_cheaper").startswith("no comparable")


def test_negative_quality_metric_still_reads_below():
    # Negative ROE is a real (bad) value for a higher_is_better metric — keep comparing it.
    assert gen._read_comparison(-0.1087, 0.2436, "higher_is_better") == "por debajo de la mediana del sector"


def test_non_positive_median_has_no_reference():
    assert gen._read_comparison(10.0, 0.0, "lower_is_cheaper").startswith("sin referencia")
    assert gen._read_comparison(10.0, -2.0, "lower_is_cheaper").startswith("sin referencia")


def test_ordinary_readings_unchanged():
    assert gen._read_comparison(15.44, 18.83, "lower_is_cheaper") == "más barato que la mediana del sector"
    assert gen._read_comparison(125.96, 18.83, "lower_is_cheaper") == "más caro que la mediana del sector"
    assert gen._read_comparison(18.0, 18.83, "lower_is_cheaper") == "en línea con la mediana del sector"


# -- _compute_sector_stats ---------------------------------------------------------------------------

def _snap(sector, **fields):
    return {"fields": fields, "categories": {"sector": sector}}


def test_negative_multiples_stay_out_of_the_sector_median():
    snaps = {
        "A": _snap("Tech", **{_EV_EBITDA: "10.00", _ROE: "20.00%"}),
        "B": _snap("Tech", **{_EV_EBITDA: "20.00", _ROE: "-5.00%"}),
        "C": _snap("Tech", **{_EV_EBITDA: "30.00", _ROE: "30.00%"}),
        "D": _snap("Tech", **{_EV_EBITDA: "-50.00", _ROE: "10.00%"}),
    }
    stats = gen._compute_sector_stats(snaps)["Tech"]
    assert stats[_EV_EBITDA] == {"median": 20.0, "n": 3}  # -50 excluded
    assert stats[_ROE]["n"] == 4  # a negative ROE is a real value and stays in


# -- _growth_note ------------------------------------------------------------------------------------

def _q(values, start_year=24):
    names = []
    year, quarter = start_year, 1
    for _ in values:
        names.append(f"Q{quarter} '{year}")
        quarter += 1
        if quarter == 5:
            quarter, year = 1, year + 1
    return [{"name": n, "value": v} for n, v in zip(names, values)]


def test_growth_note_uses_trailing_four_quarters_vs_the_four_before():
    # PLTR's real quarterly sales ($mm) as of 2026-12-16: Q3 '24 .. Q3 '26.
    pltr = [725.516, 827.519, 883.855, 1003.697, 1181.092, 1406.802, 1632.583, 1935.464, 2313.411]
    quarterly = [{"name": n, "value": v} for n, v in zip(
        ["Q3 '24", "Q4 '24", "Q1 '25", "Q2 '25", "Q3 '25", "Q4 '25", "Q1 '26", "Q2 '26", "Q3 '26"], pltr)]
    charts = {"sales": {"quarterly": quarterly, "annual": [
        {"name": "2025", "value": 4475.4}, {"name": "TTM", "value": 7288.26, "isOutlined": True}]}}
    note = gen._growth_note(charts)
    assert note.startswith("Ventas de los últimos 12 meses creciendo 87.1%")
    assert "Q4 '25–Q3 '26 vs. Q4 '24–Q3 '25" in note


def test_growth_note_falls_back_to_two_full_fiscal_years_never_ttm():
    charts = {"sales": {"quarterly": _q([10, 11, 12]), "annual": [
        {"name": "2024", "value": 100.0}, {"name": "2025", "value": 120.0},
        {"name": "TTM", "value": 150.0, "isOutlined": True}]}}
    assert gen._growth_note(charts) == "Ventas creciendo 20.0% en el año fiscal 2025 vs. 2024."


def test_growth_note_falling_sales_and_missing_history():
    charts = {"sales": {"quarterly": _q([100] * 4 + [90] * 4)}}
    assert "cayendo 10.0%" in gen._growth_note(charts)
    assert gen._growth_note({"sales": {"annual": [{"name": "TTM", "value": 1, "isOutlined": True}]}}) is None
    assert gen._growth_note(None) is None
