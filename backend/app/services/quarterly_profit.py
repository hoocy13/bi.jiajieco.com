from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from threading import Lock
from time import monotonic

from sqlalchemy import text


def quarterly_profit(ods, prices, year: int, quarter: int) -> dict:
    first_month = (quarter - 1) * 3 + 1
    start = date(year, first_month, 1)
    end = date(year + 1, 1, 1) if quarter == 4 else date(year, first_month + 3, 1)
    result = profit_period(ods, prices, start, end)
    return {"year": year, "quarter": quarter, "months": result["months"], "summary": result["summary"]}


_annual_rows_lock = Lock()
_annual_rows_cache = None
_ANNUAL_CACHE_TTL = 300


def _read_profit_rows(ods, start, end):
    # Match the corrected sales view: confirmed no-sale lines have zero sales.
    return ods.execute(text("""
        SELECT MONTH(d.`下单时间`) AS month,
               COALESCE(NULLIF(TRIM(d.`品牌`), ''), '未归类') AS brand,
               DATE(MAX(d.`下单时间`)) AS last_day,
               TRIM(COALESCE(d.`货品编号`, '')) AS code,
               SUM(d.`分摊后金额`) AS sales, SUM(d.`数量`) AS quantity
        FROM `dwd`.`销售折后分摊明细` d
        WHERE d.`下单时间` >= :start AND d.`下单时间` < :end
          AND TRIM(d.`货品分类`) IN ('正装', '小样')
          AND d.`数量` > 0 AND d.`分摊后金额` > 0
          AND NOT EXISTS (
              SELECT 1 FROM `dwd`.`销售金额核实结论` r
              WHERE r.`order_no` = d.`订单编号` AND r.`channel` = d.`销售渠道`
                AND r.`decision` = 'confirmed_no_sale' AND r.`active` = 1
          )
        GROUP BY month, brand, code
    """), {"start": start, "end": end}).mappings().all()


def _read_annual_rows(ods, start, end):
    global _annual_rows_cache

    key = (ods.get_bind(), start, end)
    with _annual_rows_lock:
        cached = _annual_rows_cache
        if cached and cached[0] == key and cached[1] > monotonic():
            return cached[2]
        rows = _read_profit_rows(ods, start, end)
        _annual_rows_cache = (key, monotonic() + _ANNUAL_CACHE_TTL, rows)
        return rows


def profit_period(ods, prices, start: date, end: date, *, cache=False) -> dict:
    rows = (_read_annual_rows if cache else _read_profit_rows)(ods, start, end)
    fields = ("sale_amount", "priced_amount", "estimated_cost")
    def empty_totals():
        return dict.fromkeys(fields, Decimal(0))

    last_day = None
    months = defaultdict(empty_totals)
    brands = defaultdict(empty_totals)
    summary = empty_totals()
    for row in rows:
        last_day = max(last_day, row["last_day"]) if last_day else row["last_day"]
        revision = prices.get(row["code"])
        for totals in (months[row["month"]], brands[row["brand"]], summary):
            totals["sale_amount"] += row["sales"]
            if revision and revision.price > 0:
                totals["priced_amount"] += row["sales"]
                totals["estimated_cost"] += row["quantity"] * revision.price

    def metrics(totals):
        sales, priced, cost = (totals[field] for field in fields)
        profit = priced - cost
        return {
            **totals,
            "estimated_profit": profit if priced else None,
            "missing_cost_amount": sales - priced,
            "margin_rate": round(profit / priced * 100, 2) if priced else None,
            "coverage_rate": round(priced / sales * 100, 2) if sales else None,
        }

    return {
        "start_date": start,
        "end_date": last_day,
        "months": [
            {"month": month, **metrics(months[month])}
            for month in range(start.month, (end - timedelta(days=1)).month + 1)
        ],
        "breakdown": [{"label": brand, **metrics(totals)} for brand, totals in brands.items()],
        "summary": metrics(summary),
    }
