"""Data for the interactive cash balance chart on the forecast page."""
from datetime import date, timedelta

import cashflow_core as core

# Wording shown in the chart's legend and hover box. Change it here.
LABELS = {
    "past": "Past balance",
    "forecast": "Forecast",
    "range": "Rough 80% range",
    "scenario": "Prediction scenario",
    "threshold": "Threshold",
    "today": "Cash today",
}


def _week_end(week_start):
    return (date.fromisoformat(week_start) + timedelta(days=6)).isoformat()


def build(tx, start_balance, base, what_if=None):
    """Return a JSON-friendly dict: past balances, the forecast, and an optional scenario."""
    past = [{"date": p["date"], "value": p["balance"]}
            for p in core.history_balance(tx, start_balance)]
    forecast = [{"date": _week_end(w["week_start"]), "value": w["ending_balance"],
                 "low": w["low"], "high": w["high"]} for w in base["weeks"]]
    scenario = None
    if what_if is not None:
        scenario = [{"date": _week_end(w["week_start"]), "value": w["ending_balance"]}
                    for w in what_if["weeks"]]
    return {"as_of": base["as_of"], "start_balance": base["start_balance"],
            "threshold": base["threshold"] or None, "past": past, "forecast": forecast,
            "scenario": scenario, "labels": LABELS}
