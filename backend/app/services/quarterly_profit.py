from datetime import date
from decimal import Decimal

from sqlalchemy import text


def quarterly_profit(ods, prices, year: int, quarter: int) -> dict:
    first_month = (quarter - 1) * 3 + 1
    start = date(year, first_month, 1)
    end = date(year + 1, 1, 1) if quarter == 4 else date(year, first_month + 3, 1)
    rows = ods.execute(text("""
        SELECT MONTH(`下单时间`) AS month, TRIM(COALESCE(`货品编号`, '')) AS code,
               SUM(`分摊后金额`) AS sales, SUM(`数量`) AS quantity
        FROM `dwd`.`销售单明细账_品牌补全`
        WHERE `下单时间` >= :start AND `下单时间` < :end
          AND TRIM(`货品分类`) IN ('正装', '小样')
          AND `数量` > 0 AND `分摊后金额` > 0
        GROUP BY 1, 2
    """), {"start": start, "end": end}).mappings()
    fields = ("sale_amount", "priced_amount", "estimated_cost")
    months = {month: dict.fromkeys(fields, Decimal(0)) for month in range(first_month, first_month + 3)}
    for row in rows:
        totals = months[row["month"]]
        totals["sale_amount"] += row["sales"]
        revision = prices.get(row["code"])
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
        "year": year,
        "quarter": quarter,
        "months": [{"month": month, **metrics(totals)} for month, totals in months.items()],
        "summary": metrics({field: sum(totals[field] for totals in months.values()) for field in fields}),
    }
