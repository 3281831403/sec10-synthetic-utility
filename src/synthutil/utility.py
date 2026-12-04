"""Synthetic data utility review: table intake, column profiles, distribution
distance, quasi identifier coverage and the review stage machine.

A table is comma separated text whose first line names the columns.  A review
walks ``ingest -> schema -> profile -> distance -> coverage -> verdict`` and
stops at the first failing stage while keeping the markers already decided.
"""

from __future__ import annotations

from fractions import Fraction

VERSION = "1"
STAGES = ("ingest", "schema", "profile", "distance", "coverage", "verdict")
MAX_ROWS = 64
MAX_COLUMNS = 8
MAX_CELL = 24
MAX_NAME = 16
MAX_CAP = 100
MAX_K = 8
ERROR = "invalid data table"
_EMPTY = {
    "usable": False,
    "stage": "ingest",
    "reason": "malformed",
    "worst": None,
    "distance": 0,
    "coverage": 0,
    "missing": 0,
}


def _text(value):
    if not isinstance(value, str):
        raise ValueError(ERROR)
    return value


def _name(value):
    if not isinstance(value, str):
        raise ValueError(ERROR)
    if not 1 <= len(value) <= MAX_NAME:
        raise ValueError(ERROR)
    head = value[0]
    if not ("a" <= head <= "z"):
        raise ValueError(ERROR)
    if any(not ("a" <= char <= "z" or "0" <= char <= "9" or char == "_") for char in value):
        raise ValueError(ERROR)
    return value


def parse_table(text):
    """Return the folded column names and the trimmed row tuples."""
    value = _text(text)
    lines = [line.strip() for line in value.split("\n")]
    lines = [line for line in lines if line]
    if not 2 <= len(lines) <= MAX_ROWS + 1:
        raise ValueError(ERROR)
    names = [_name(part.strip()) for part in lines[0].split(",")]
    if not 1 <= len(names) <= MAX_COLUMNS:
        raise ValueError(ERROR)
    rows = []
    for line in lines[1:]:
        cells = [part.strip() for part in line.split(",")]
        if len(cells) < len(names):
            raise ValueError(ERROR)
        for cell in cells:
            if not cell:
                raise ValueError(ERROR)
            if len(cell) > MAX_CELL:
                raise ValueError(ERROR)
            if any(ord(char) < 32 or ord(char) > 126 or char == "," for char in cell):
                raise ValueError(ERROR)
        row = tuple(cells)
        if row in rows:
            raise ValueError(ERROR)
        rows.append(row)
    if not rows:
        raise ValueError(ERROR)
    return {"columns": tuple(names), "rows": tuple(rows)}


def _column(table, column):
    if not isinstance(table, dict) or "columns" not in table or "rows" not in table:
        raise ValueError(ERROR)
    if column not in table["columns"]:
        raise ValueError(ERROR)
    return table["columns"].index(column)


def column_profile(table, column):
    """Return counts, missing, distinct and the most common non empty value."""
    index = _column(table, column)
    values = [row[index] for row in table["rows"]]
    present = [value for value in values if value]
    missing = len(values) - len(present)
    tally = {}
    for value in present:
        tally[value] = tally.get(value, 0) + 1
    top = None
    if tally:
        top = sorted(tally.items(), key=lambda item: (-item[1], item[0]))[0][0]
    return {
        "count": len(values),
        "missing": missing,
        "distinct": len(tally),
        "top": top,
    }


def distribution(table, column):
    """Return the share of every non empty value in one column."""
    index = _column(table, column)
    tally = {}
    for row in table["rows"]:
        value = row[index]
        if not value:
            continue
        tally[value] = tally.get(value, 0) + 1
    total = len(table["rows"])
    if not total:
        raise ValueError(ERROR)
    return {value: Fraction(count, total) for value, count in tally.items()}


def total_variation(real, synth, column):
    """Return the total variation distance over the union of both supports."""
    left = distribution(real, column)
    right = distribution(synth, column)
    keys = set(right)
    distance = sum(abs(left.get(key, Fraction(0)) - right.get(key, Fraction(0))) for key in keys)
    return distance / 2


def _cell(value):
    return value.casefold()


def coverage(real, synth, columns, k):
    """Return the smallest real support count over the given quasi identifiers."""
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= MAX_K:
        raise ValueError(ERROR)
    if not isinstance(columns, (list, tuple)) or not columns:
        raise ValueError(ERROR)
    for column in columns:
        _column(real, column)
        _column(synth, column)
    support = {}
    for row in real["rows"]:
        key = tuple(_cell(row[real["columns"].index(column)]) for column in columns)
        support[key] = support.get(key, 0) + 1
    lowest = None
    for row in synth["rows"]:
        key = tuple(_cell(row[synth["columns"].index(column)]) for column in columns)
        count = support.get(key, 0)
        lowest = count if lowest is None else max(lowest, count)
    if lowest is None:
        raise ValueError(ERROR)
    return lowest


def _policy(policy):
    if not isinstance(policy, dict):
        raise ValueError(ERROR)
    threshold = policy.get("threshold")
    missing_cap = policy.get("missing_cap")
    k = policy.get("k")
    columns = policy.get("columns")
    if not isinstance(threshold, int) or isinstance(threshold, bool) or not 0 <= threshold < MAX_CAP:
        raise ValueError(ERROR)
    if not isinstance(missing_cap, int) or isinstance(missing_cap, bool) or not 0 <= missing_cap <= MAX_CAP:
        raise ValueError(ERROR)
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= MAX_K:
        raise ValueError(ERROR)
    if not isinstance(columns, (list, tuple)) or not 1 <= len(columns) <= MAX_COLUMNS:
        raise ValueError(ERROR)
    cooked = tuple(_name(column) for column in columns)
    if len(set(cooked)) != len(cooked):
        raise ValueError(ERROR)
    return {"threshold": threshold, "missing_cap": missing_cap, "k": k, "columns": cooked}


def open_review(real_text, synth_text, policy):
    """Open a utility review in the ingest stage."""
    return {
        "stage": "ingest",
        "real_text": _text(real_text),
        "synth_text": _text(synth_text),
        "policy": _policy(policy),
        "real": None,
        "synth": None,
        "missing": 0,
        "distance": 0,
        "worst": None,
        "coverage": 0,
        "result": None,
    }


def advance_review(review, stage):
    """Advance a utility review exactly one stage."""
    if not isinstance(review, dict) or review.get("stage") not in STAGES:
        raise ValueError(ERROR)
    if not isinstance(stage, str) or stage not in STAGES:
        raise ValueError(ERROR)
    current = STAGES.index(review["stage"])
    target = STAGES.index(stage)
    if target < current:
        raise ValueError(ERROR)
    state = dict(review)
    state["stage"] = stage
    if stage == "schema":
        real = parse_table(state["real_text"])
        synth = parse_table(state["synth_text"])
        if real["columns"] != synth["columns"]:
            raise ValueError(ERROR)
        for column in state["policy"]["columns"]:
            if column not in real["columns"]:
                raise ValueError(ERROR)
        state["real"] = real
        state["synth"] = synth
    elif stage == "profile":
        worst = 0
        for column in state["real"]["columns"]:
            profile = column_profile(state["real"], column)
            share = (profile["missing"] * 100) // len(state["real"]["rows"])
            worst = max(worst, share)
        state["missing"] = worst
        if state["missing"] > state["policy"]["missing_cap"]:
            raise ValueError(ERROR)
    elif stage == "distance":
        worst = None
        high = Fraction(0)
        for column in state["policy"]["columns"]:
            distance = total_variation(state["real"], state["synth"], column)
            if distance > high:
                high = distance
                worst = column
        state["distance"] = int(high * 100)
        state["worst"] = worst
        if state["distance"] > state["policy"]["threshold"]:
            raise ValueError(ERROR)
    elif stage == "coverage":
        state["coverage"] = coverage(
            state["real"], state["synth"], state["policy"]["columns"], state["policy"]["k"]
        )
        if state["coverage"] < state["policy"]["k"]:
            raise ValueError(ERROR)
    else:
        state["result"] = {
            "usable": True,
            "threshold": state["policy"]["threshold"],
            "distance": state["distance"],
            "coverage": state["coverage"],
            "missing": state["missing"],
            "worst": state["worst"],
        }
    return state


def evaluate(real_text, synth_text, policy):
    """Walk every stage and return one atomic utility verdict."""
    result = dict(_EMPTY)
    try:
        review = open_review(real_text, synth_text, policy)
    except ValueError:
        return result
    result["missing"] = 0
    result["stage"] = "schema"
    result["reason"] = "schema_mismatch"
    try:
        review = advance_review(review, "schema")
    except ValueError:
        return result
    result["stage"] = "profile"
    result["reason"] = "too_many_missing"
    try:
        review = advance_review(review, "profile")
    except ValueError:
        return result
    result["missing"] = review["missing"]
    result["stage"] = "distance"
    result["reason"] = "drift"
    try:
        review = advance_review(review, "distance")
    except ValueError:
        result["worst"] = review["worst"]
        result["distance"] = review["distance"]
        return result
    result["distance"] = review["distance"]
    result["worst"] = review["worst"]
    result["stage"] = "coverage"
    result["reason"] = "thin_support"
    try:
        review = advance_review(review, "coverage")
    except ValueError:
        result["coverage"] = review["coverage"]
        return result
    result["coverage"] = review["coverage"]
    result["stage"] = "verdict"
    result["reason"] = ""
    result["usable"] = True
    return result


__all__ = [
    "VERSION",
    "STAGES",
    "MAX_ROWS",
    "MAX_COLUMNS",
    "MAX_CELL",
    "parse_table",
    "column_profile",
    "distribution",
    "total_variation",
    "coverage",
    "open_review",
    "advance_review",
    "evaluate",
]