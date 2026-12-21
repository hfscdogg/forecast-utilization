"""
Python mirror of the Healthcare Goal card (deluge/healthcare_goal_data.dg,
deluge/qbo_pl_collect.dg, deluge/healthcare_goal_block.dg).

Henry 2026-12-16: Livewire covers 50% of employee only healthcare today and
steps up to 70% when monthly recurring revenue reaches $49,000 (Dec 1
Strategic Planning notes). Henry 2026-12-18: QuickBooks is the source of
truth. Recurring revenue is Stacy's P&L definition: Invision Monitoring
Income plus Security Monitoring Income (accrual). Stacy 2026-12-21: that is
the usual RMR, before Security Discounts, which book a whole multi-year
discount in the month invoiced; discounts are read but left out.

Nothing here runs in Creator; it pins the math the Deluge must match.
"""

import math
from datetime import date, timedelta

ACCT_INVISION = "242"
ACCT_SECURITY = "245"
ACCT_SECURITY_DISCOUNTS = "246"
ACCOUNTS = (ACCT_INVISION, ACCT_SECURITY, ACCT_SECURITY_DISCOUNTS)
RMR_ACCOUNTS = (ACCT_INVISION, ACCT_SECURITY)

CLOSE_LAG_DAYS = 15
TARGET_RMR = 49000
DEADLINE = date(2027, 12, 31)
AVG_PLAN_ALL = 50.54
AVG_PLAN_INVISION = 44.42
AVG_PLAN_SECURITY = 53.80


def collect_accounts(rows, account_ids=ACCOUNTS):
    """Account id -> ColData from a QuickBooks report's Rows.Row, any depth.

    A Section's Header counts when its id matches; a Data row with the same
    id, nested inside, wins over it (mirrors qbo_pl_collect.dg).
    """
    found = {}
    for row in rows or []:
        header = (row.get("Header") or {}).get("ColData") or []
        if header and str(header[0].get("id")) in account_ids:
            found[str(header[0]["id"])] = header
        data = row.get("ColData") or []
        if data and str(data[0].get("id")) in account_ids:
            found[str(data[0]["id"])] = data
        sub = (row.get("Rows") or {}).get("Row")
        if sub:
            found.update(collect_accounts(sub, account_ids))
    return found


def months_for(today):
    """(prior_start, closed_start, closed_end) for a run on `today`."""
    anchor = today - timedelta(days=CLOSE_LAG_DAYS)
    first = anchor.replace(day=1)
    closed_start = (first - timedelta(days=1)).replace(day=1)
    closed_end = first - timedelta(days=1)
    prior_start = (closed_start - timedelta(days=1)).replace(day=1)
    return prior_start, closed_start, closed_end


def _cell(cells, col):
    if not cells or len(cells) <= col:
        return 0.0
    raw = cells[col].get("value")
    return float(raw) if raw not in (None, "") else 0.0


def rmr_by_column(report):
    """{1: prior month RMR, 2: closed month RMR} from the two-month P&L."""
    found = collect_accounts((report.get("Rows") or {}).get("Row"))
    return {col: round(sum(_cell(found.get(a), col) for a in RMR_ACCOUNTS), 2)
            for col in (1, 2)}


def plans_per_week(gap, today, price):
    weeks = max((DEADLINE - today).days / 7.0, 1)
    return round(math.ceil(max(gap, 0) / price) / weeks, 1)


def money(amount):
    return "${:,}".format(int(round(abs(amount))))
