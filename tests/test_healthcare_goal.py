from datetime import date

import healthcare_goal as hg


def _pl(nov, oct_):
    """A two-month P&L shaped like QuickBooks' JSON, Other Income only."""
    def cells(label, acct, a, b):
        return [{"value": label, "id": acct}, {"value": a}, {"value": b}, {"value": ""}]
    return {"Rows": {"Row": [{
        "type": "Section",
        "Header": {"ColData": [{"value": "Net Other Income"}]},
        "Rows": {"Row": [{
            "type": "Section",
            "Header": {"ColData": [{"value": "Other Income"}]},
            "Rows": {"Row": [
                {"type": "Data", "ColData": cells("Interest Earned", "241", "12.00", "34.00")},
                {"type": "Section",
                 "Header": {"ColData": cells("Invision Monitoring Income", "242", oct_[0], nov[0])},
                 "Rows": {"Row": [{"type": "Data", "ColData": cells("Invision Expense (Parasol)", "277", "-5000.00", "-5100.00")}]}},
                {"type": "Section",
                 "Header": {"ColData": cells("Security Monitoring Income", "245", oct_[1], nov[1])},
                 "Rows": {"Row": [
                     {"type": "Data", "ColData": cells("Security Discounts", "246", oct_[2], nov[2])},
                     {"type": "Data", "ColData": cells("Security Monitoring Expenses", "278", "-9000.00", "-9100.00")},
                 ]}},
            ]},
        }]},
    }]}}


def test_rmr_is_invision_plus_security_before_discounts():
    report = _pl(("10000.50", "30000.25", "-4000.00"), ("11000.00", "30500.00", "-4100.00"))
    by_col = hg.rmr_by_column(report)
    assert by_col[2] == 40000.75
    assert by_col[1] == 41500.0
    assert round(by_col[2] - by_col[1], 2) == -1499.25


def test_expenses_and_other_accounts_are_left_out():
    found = hg.collect_accounts(_pl(("1", "2", "-3"), ("0", "0", "0"))["Rows"]["Row"])
    assert set(found) == {"242", "245", "246"}


def test_data_row_wins_over_header_for_parent_postings():
    rows = [{"type": "Section",
             "Header": {"ColData": [{"value": "Security Monitoring Income", "id": "245"}, {"value": ""}, {"value": ""}]},
             "Rows": {"Row": [{"type": "Data", "ColData": [{"value": "Security Monitoring Income", "id": "245"}, {"value": "100"}, {"value": "200"}]}]}}]
    assert hg.collect_accounts(rows)["245"][2]["value"] == "200"


def test_missing_cells_count_as_zero():
    report = _pl(("", "30000.25", ""), ("", "", ""))
    assert hg.rmr_by_column(report) == {1: 0.0, 2: 30000.25}


def test_closed_month_waits_for_the_books_to_close():
    assert hg.months_for(date(2026, 12, 21))[1] == date(2026, 11, 1)
    assert hg.months_for(date(2027, 1, 4))[1] == date(2026, 11, 1)
    prior, closed, end = hg.months_for(date(2027, 1, 18))
    assert (prior, closed, end) == (date(2026, 11, 1), date(2026, 12, 1), date(2026, 12, 31))


def test_plans_a_week_for_a_dec_21_send():
    gap = 8200
    today = date(2026, 12, 21)
    assert hg.plans_per_week(gap, today, hg.AVG_PLAN_ALL) == 3.0
    assert hg.plans_per_week(gap, today, hg.AVG_PLAN_SECURITY) == 2.9
    assert hg.plans_per_week(0, today, hg.AVG_PLAN_ALL) == 0.0


def test_money_format():
    assert hg.money(36000.75) == "$36,001"
    assert hg.money(8199.5) == "$8,200"
    assert hg.money(-808.2) == "$808"
