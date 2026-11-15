import pandas as pd
import pytest

import cashflow_core as core
import planning
from conftest import SAMPLE_BYTES


@pytest.fixture(scope="module")
def tx():
    return core.parse_transactions(SAMPLE_BYTES)[0]


def titles(items):
    return [i["title"] for i in items]


def test_plan_is_sorted_by_urgency(tx):
    plan = planning.build_plan(tx, core.forecast(tx, 25000, {"threshold": 15000}), 25000)
    order = [planning.ORDER[i["status"]] for i in plan]
    assert order == sorted(order)
    assert all(i["finding"] and i["suggestion"] for i in plan)


def test_tight_week_math(tx):
    scenario = {"threshold": 15000, "revenue_change_pct": -20, "one_time_expense": 8000,
                "one_time_week": 3}
    result = core.forecast(tx, 25000, scenario)
    item = planning.tight_week_item(result)
    assert item["status"] == "act"
    assert item["numbers"]["shortfall"] == pytest.approx(15000 - result["lowest_balance"], abs=0.01)
    weeks = item["numbers"]["weeks_until"]
    assert item["numbers"]["weekly_set_aside"] == pytest.approx(
        item["numbers"]["shortfall"] / weeks, abs=0.01)


def test_no_crunch_when_cash_stays_above_alert(tx):
    item = planning.tight_week_item(core.forecast(tx, 25000, {"threshold": 15000}))
    assert item["status"] == "good"


def test_cushion_levels(tx):
    result = core.forecast(tx, 25000)
    weekly = planning.weekly_spending(tx)
    assert planning.cushion_item(weekly * 2, weekly, result)["status"] == "act"
    assert planning.cushion_item(weekly * 8, weekly, result)["status"] == "watch"
    assert planning.cushion_item(weekly * 20, weekly, result)["status"] == "good"


def test_tax_set_aside(tx):
    item = planning.tax_item(tx, core.forecast(tx, 25000))
    assert item["numbers"]["amount"] == -4500
    assert item["numbers"]["weekly_set_aside"] > 0


def test_extra_payday_is_not_a_cost_increase(tx):
    # The last 90 days of the sample have 7 paydays vs 6 before; amounts didn't change.
    assert "Payroll costs are rising" not in titles(planning.spending_trend_items(tx))


def test_real_price_rise_is_flagged(tx):
    changed = tx.copy()
    recent = (changed["date"] > changed["date"].max() - pd.Timedelta(days=90)) & \
        (changed["category"] == "Supplies & inventory")
    changed.loc[recent, "amount"] *= 1.3
    assert "Supplies & inventory costs are rising" in titles(
        planning.spending_trend_items(changed))


def test_never_recommends_specific_investments(tx):
    scenarios = [{}, {"revenue_change_pct": 50}, {"threshold": 15000, "revenue_change_pct": -30}]
    for scenario in scenarios:
        for balance in [5000, 25000, 200000]:
            plan = planning.build_plan(tx, core.forecast(tx, balance, scenario), balance)
            text = " ".join(i["finding"] + " " + i["suggestion"] for i in plan).lower()
            for word in ["stock", "bond", "crypto", "etf", "mutual fund", "index fund"]:
                assert word not in text
