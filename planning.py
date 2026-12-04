"""Turn a forecast into plain-language planning suggestions.

Every suggestion comes from the business's own numbers and shows its math. This is general
cash-management guidance (cushions, set-asides, cost trends). It deliberately does NOT
recommend investments or give tax or legal conclusions, which are regulated advice.
"""
from datetime import timedelta

import pandas as pd

import cashflow_core as core

MIN_CUSHION_WEEKS = 4        # about one month of expenses
GOAL_CUSHION_WEEKS = 13      # about three months, a common small-business goal
TREND_MIN_CHANGE = 0.15      # flag categories that rose 15% or more...
TREND_MIN_DOLLARS = 500      # ...and by at least this much
ORDER = {"act": 0, "watch": 1, "good": 2}


def _money(value):
    return f"-${abs(value):,.0f}" if value < 0 else f"${value:,.0f}"


def _day(iso):
    d = pd.Timestamp(iso)
    return f"{d:%b} {d.day}"


def weekly_spending(tx, weeks=12):
    """Average weekly money out over the last `weeks` weeks."""
    as_of = tx["date"].max()
    recent = tx[(tx["date"] > as_of - timedelta(days=7 * weeks)) & (tx["amount"] < 0)]
    return float(-recent["amount"].sum() / weeks)


def _week_index(result, week_start):
    return next(i for i, w in enumerate(result["weeks"]) if w["week_start"] == week_start)


def cushion_item(start_balance, avg_out, result):
    weeks = start_balance / avg_out if avg_out > 0 else float("inf")
    minimum, goal = MIN_CUSHION_WEEKS * avg_out, GOAL_CUSHION_WEEKS * avg_out
    numbers = {"weeks_of_expenses": round(weeks, 1), "weekly_spending": round(avg_out, 2)}
    if weeks < MIN_CUSHION_WEEKS:
        gap = minimum - start_balance
        step = gap / 26
        reached = next((w for w in result["weeks"] if w["ending_balance"] >= minimum
                        and all(x["ending_balance"] >= minimum
                                for x in result["weeks"][result["weeks"].index(w):])), None)
        if reached:
            how = (f"Your forecast gets there by the week of {_day(reached['week_start'])} if you "
                   "keep the extra cash in the reserve instead of spending it.")
        else:
            how = f"Setting aside {_money(step)} a week would get you there in about 6 months."
        return {"status": "act", "title": "Build a cash cushion",
                "finding": f"Your cash today covers about {weeks:.1f} weeks of spending "
                           f"(you spend about {_money(avg_out)} a week).",
                "suggestion": f"Aim for at least {MIN_CUSHION_WEEKS} weeks of spending, about "
                              f"{_money(minimum)}. {how}",
                "numbers": dict(numbers, target=round(minimum, 2), weekly_set_aside=round(step, 2),
                                reached_week=reached["week_start"] if reached else None)}
    if weeks < GOAL_CUSHION_WEEKS:
        gap = goal - start_balance
        return {"status": "watch", "title": "Grow your cash cushion",
                "finding": f"Your cash today covers about {weeks:.1f} weeks of spending.",
                "suggestion": f"Many small businesses aim for about 3 months ({_money(goal)} for "
                              f"you). You're {_money(gap)} short of that. Putting part of each "
                              "strong week aside closes the gap over time.",
                "numbers": dict(numbers, target=round(goal, 2))}
    return {"status": "good", "title": "Healthy cash cushion",
            "finding": f"Your cash covers about {weeks:.0f} weeks of spending, more than the "
                       "3 months many small businesses aim for.",
            "suggestion": "Keep this cushion in place before committing to large new costs.",
            "numbers": numbers}


def tight_week_item(result):
    threshold = result["threshold"]
    lowest, week = result["lowest_balance"], result["lowest_week_start"]
    problem = result["first_below_threshold"] or lowest < 0
    if not problem:
        room = lowest - threshold
        detail = (f", {_money(room)} above your threshold" if threshold else "")
        return {"status": "good", "title": "No cash crunch in sight",
                "finding": f"Your tightest week is {_day(week)}, at {_money(lowest)}{detail}.",
                "suggestion": "No action needed. Check again after business changes or "
                              "every month.",
                "numbers": {"lowest_balance": lowest}}
    target = max(threshold, 0)
    shortfall = target - lowest
    index = _week_index(result, week)
    weeks_before = max(index, 1)
    step = shortfall / weeks_before
    start = pd.Timestamp(week)
    window_start = (start - timedelta(days=7)).date().isoformat()
    window_end = (start + timedelta(days=6)).date().isoformat()
    big = sorted((s for s in result["scheduled"]
                  if window_start <= s["date"] <= window_end and s["amount"] < 0),
                 key=lambda s: s["amount"])[:3]
    due = "; ".join(f"{s['payee']} ({_money(-s['amount'])} on {_day(s['date'])})" for s in big)
    level = f"your {_money(threshold)} threshold" if threshold else "zero"
    finding = (f"Cash is projected to bottom out at {_money(lowest)} in the week of {_day(week)}, "
               f"{_money(shortfall)} below {level}.")
    if due:
        finding += f" Big payments around then: {due}."
    return {"status": "act", "title": "Prepare for a tight week",
            "finding": finding,
            "suggestion": f"Setting aside {_money(step)} a week until then would cover the gap. "
                          "Other options: ask customers with open invoices to pay sooner, ask a "
                          "supplier to move a payment a week or two later, or arrange a line of "
                          "credit now, before you need it.",
            "numbers": {"shortfall": round(shortfall, 2), "weeks_until": index,
                        "weekly_set_aside": round(step, 2)}}


def tax_item(tx, result):
    taxes = [s for s in result["scheduled"] if s.get("category") == "Taxes"]
    if not taxes:
        had_taxes = (tx["category"] == "Taxes").any()
        if had_taxes:
            return None
        return {"status": "watch", "title": "No tax payments found",
                "finding": "Your history has no tax payments, so none are in this forecast.",
                "suggestion": "If your business pays estimated or sales taxes, add them as a "
                              "Prediction expense so they don't come as a surprise. A tax "
                              "professional can tell you what you owe and when.",
                "numbers": {}}
    nxt = taxes[0]
    days = (pd.Timestamp(nxt["date"]) - pd.Timestamp(result["as_of"])).days
    weeks = max(days // 7, 1)
    step = -nxt["amount"] / weeks
    return {"status": "watch", "title": "Set aside money for taxes",
            "finding": f"A tax payment of about {_money(-nxt['amount'])} is expected around "
                       f"{_day(nxt['date'])}, based on last year's payment dates.",
            "suggestion": f"Setting aside {_money(step)} a week until then keeps it from landing "
                          "all at once. Amounts can change from year to year, so confirm them "
                          "with your accountant.",
            "numbers": {"amount": nxt["amount"], "date": nxt["date"],
                        "weekly_set_aside": round(step, 2)}}


REVIEW_HINTS = {
    "Payroll": "Check whether this matches planned raises, new hires or extra hours.",
    "Supplies & inventory": "Check whether this follows busier sales or rising prices; "
                            "comparing suppliers can help if prices went up.",
}


def _typical_cost(window, recurring, days):
    """Typical spending per category for a window: recurring bills at their usual amount
    and frequency (so an extra payday doesn't look like a cost increase), plus everything else."""
    keys = window["description"].map(core._payee_key)
    totals = {}
    seen = set()
    for item in recurring:
        if item["amount"] >= 0:
            continue
        rows = window[(keys == item["key"]) & (window["amount"] < 0)]
        if rows.empty:
            continue
        seen.add(item["key"])
        per_window = -rows["amount"].median() * days / item["gap_days"]
        totals[item["category"]] = totals.get(item["category"], 0) + per_window
    others = window[~keys.isin(seen) & (window["amount"] < 0)]
    for category, value in (-others.groupby("category")["amount"].sum()).items():
        totals[category] = totals.get(category, 0) + value
    return totals


def spending_trend_items(tx, days=90):
    as_of = tx["date"].max()
    recent = tx[tx["date"] > as_of - timedelta(days=days)]
    before = tx[(tx["date"] <= as_of - timedelta(days=days))
                & (tx["date"] > as_of - timedelta(days=2 * days))]
    if before.empty:
        return []
    recurring = core.detect_recurring(tx, as_of)
    now = _typical_cost(recent, recurring, days)
    then = _typical_cost(before, recurring, days)
    items = []
    for category, value in now.items():
        old = then.get(category, 0)
        if old <= 0:
            continue
        change = value / old - 1
        if change >= TREND_MIN_CHANGE and value - old >= TREND_MIN_DOLLARS:
            items.append({
                "status": "watch", "title": f"{category} costs are rising",
                "finding": f"Your typical {category.lower()} spending was about {_money(value)} "
                           f"over the last 90 days, up {change:.0%} from about {_money(old)} in "
                           "the 90 days before.",
                "suggestion": REVIEW_HINTS.get(category, "Check whether this is expected, such "
                                               "as a busier season or a planned purchase."),
                "numbers": {"recent": round(float(value), 2), "previous": round(float(old), 2),
                            "change_pct": round(change * 100, 1)}})
    items.sort(key=lambda i: i["numbers"]["previous"] - i["numbers"]["recent"])
    return items[:2]


def spare_cash_item(result, avg_out, cushion_status, tight_status):
    if cushion_status == "act" or tight_status == "act":
        return None
    keep = max(result["threshold"], MIN_CUSHION_WEEKS * avg_out)
    spare = result["lowest_balance"] - keep
    if spare < 1000:
        return None
    return {"status": "good", "title": "Cash you may not need soon",
            "finding": f"Even at its lowest point, the forecast keeps about {_money(spare)} above "
                       f"a {_money(keep)} cushion over the next 13 weeks.",
            "suggestion": "Options business owners often weigh: grow the cushion toward 3 months, "
                          "pay down debt early, or plan an investment in the business such as "
                          "equipment. Talk to your accountant before big decisions.",
            "numbers": {"spare": round(spare, 2), "cushion": round(keep, 2)}}


def build_plan(tx, result, start_balance):
    """Return planning suggestions, most urgent first."""
    avg_out = weekly_spending(tx)
    cushion = cushion_item(start_balance, avg_out, result)
    tight = tight_week_item(result)
    items = [tight, cushion, tax_item(tx, result), *spending_trend_items(tx),
             spare_cash_item(result, avg_out, cushion["status"], tight["status"])]
    items = [i for i in items if i]
    return sorted(items, key=lambda i: ORDER[i["status"]])
