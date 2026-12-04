"""Public contract tests for synthetic data utility review."""

from __future__ import annotations

from fractions import Fraction

import pytest

from synthutil import (
    advance_review,
    column_profile,
    coverage,
    distribution,
    evaluate,
    open_review,
    parse_table,
    total_variation,
)

REAL = (
    "id,region,plan\n"
    "1,north,basic\n"
    "2,north,plus\n"
    "3,south,basic\n"
    "4,south,\n"
    "5,east,plus\n"
    "6,north,plus"
)
SYNTH = "id,region,plan\n9,north,basic\n10,north,plus\n11,south,basic\n12,west,plus"
SUB = "id,region,plan\n9,north,basic\n10,north,plus\n11,south,basic"
POLICY = {"threshold": 40, "missing_cap": 30, "k": 1, "columns": ("region", "plan")}


def test_table_intake_folds_names_and_rejects_duplicates() -> None:
    table = parse_table(REAL)
    assert table["columns"] == ("id", "region", "plan")
    assert len(table["rows"]) == 6
    assert parse_table(REAL.replace("id,region,plan", "ID,Region,Plan"))["columns"] == (
        "id", "region", "plan")
    with pytest.raises(ValueError):
        parse_table(REAL.replace("id,region,plan", "id,id,plan"))
    with pytest.raises(ValueError):
        parse_table(REAL + "\n7,north,plus,extra")
    with pytest.raises(ValueError):
        parse_table(REAL + "\n1,north,basic")


def test_profile_counts_missing_and_top_value() -> None:
    table = parse_table(REAL)
    assert column_profile(table, "plan") == {
        "count": 5, "missing": 1, "distinct": 2, "top": "plus"}
    assert column_profile(table, "region") == {
        "count": 6, "missing": 0, "distinct": 3, "top": "north"}
    with pytest.raises(ValueError):
        column_profile(table, "age")


def test_distribution_and_total_variation() -> None:
    real = parse_table(REAL)
    synth = parse_table(SYNTH)
    shares = distribution(real, "plan")
    assert shares == {"basic": Fraction(2, 5), "plus": Fraction(3, 5)}
    assert total_variation(real, synth, "plan") == Fraction(1, 10)
    assert total_variation(real, synth, "region") == Fraction(1, 4)
    assert total_variation(real, synth, "region") == total_variation(synth, real, "region")
    assert total_variation(real, real, "region") == 0


def test_coverage_reports_the_thinnest_support() -> None:
    real = parse_table(REAL)
    sub = parse_table(SUB)
    full = parse_table(SYNTH)
    assert coverage(real, sub, ("region", "plan"), 1) == 1
    assert coverage(real, sub, ("region",), 1) == 2
    assert coverage(real, full, ("region", "plan"), 1) == 0
    with pytest.raises(ValueError):
        coverage(real, sub, ("region", "plan"), 0)
    with pytest.raises(ValueError):
        coverage(real, sub, ("region", "plan"), 9)
    with pytest.raises(ValueError):
        coverage(real, sub, ("region", "age"), 1)


def test_review_walks_every_stage_and_gates_on_the_policy() -> None:
    review = open_review(REAL, SUB, POLICY)
    with pytest.raises(ValueError):
        advance_review(review, "distance")
    assert evaluate(REAL, SUB, POLICY) == {
        "usable": True,
        "stage": "verdict",
        "reason": "",
        "worst": "plan",
        "distance": 26,
        "coverage": 1,
        "missing": 16,
    }
    assert review["stage"] == "ingest"
    assert review["real"] is None

