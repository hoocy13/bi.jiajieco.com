"""Import BSCM stock-analysis detail exports and read their published totals."""
import argparse
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


VALUE_FIELD = "在仓库存货值"

def snapshot_directory():
    return Path(os.getenv("PLATFORM_STOCK_ANALYSIS_DIR", Path(__file__).resolve().parents[2] / "data" / "platform-stock-analysis"))


def read_export(path):
    from openpyxl import load_workbook

    snapshots = {}
    seen = set()
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        sheet.reset_dimensions()
        rows = iter(sheet.values)
        headers = next(rows)
        fields = ("日期", "货号", "仓信息", "品牌", VALUE_FIELD)
        columns = [headers.index(field) for field in fields]
        for row in rows:
            if not any(value is not None for value in row):
                continue
            raw_day, code, warehouse, brand, amount = (row[index] for index in columns)
            day = datetime.strptime(str(raw_day), "%Y%m%d").date().isoformat()
            key = (day, code, warehouse)
            if not isinstance(code, str) or not code.strip() or not warehouse or key in seen:
                raise ValueError("货号或仓库无效，或同日货品仓库重复")
            seen.add(key)
            value = Decimal(str(amount))
            if not value.is_finite() or value != value.quantize(Decimal("0.01")):
                raise ValueError(f"{VALUE_FIELD}必须为元，最多两位小数")
            totals = snapshots.setdefault(day, {})
            name = str(brand or "未归类").split("/", 1)[0].strip() or "未归类"
            totals[name] = totals.get(name, Decimal(0)) + value
    finally:
        workbook.close()
    if not snapshots:
        raise ValueError("库存详情没有数据")
    return {
        day: {"date": day, "basis": VALUE_FIELD, "amount": str(sum(totals.values())),
              "brands": [{"brand": name, "amount": str(value)} for name, value in sorted(totals.items())]}
        for day, totals in snapshots.items()
    }


def latest_snapshot():
    latest = max(snapshot_directory().glob("????-??-??.json"), default=None)
    if latest is None:
        return None
    snapshot = json.loads(latest.read_text(encoding="utf-8"))
    return snapshot if snapshot.get("basis") == VALUE_FIELD else None


def main():
    parser = argparse.ArgumentParser(description="导入抖音直营仓货品库存详情")
    parser.add_argument("file", type=Path)
    parser.add_argument("--expected-date", type=lambda value: datetime.strptime(value, "%Y-%m-%d").date().isoformat(),
                        help="每日同步时校验报表包含预期统计日期")
    parser.add_argument("--expected-days", type=int, choices=(1, 4), default=1,
                        help="要求报表包含截至预期统计日期的连续天数")
    parser.add_argument("--direct-warehouse", action="store_true", required=True,
                        help="确认文件是在直营仓筛选下导出的库存详情")
    args = parser.parse_args()
    snapshots = read_export(args.file)
    if args.expected_days > 1 and not args.expected_date:
        parser.error("--expected-days 需要同时指定 --expected-date")
    if args.expected_date:
        end = date.fromisoformat(args.expected_date)
        expected = {(end - timedelta(days=offset)).isoformat() for offset in range(args.expected_days)}
        missing = sorted(expected.difference(snapshots))
        if missing:
            parser.error(f"导出文件缺少统计日期 {', '.join(missing)}")
    directory = snapshot_directory()
    directory.mkdir(parents=True, exist_ok=True)
    for day, payload in snapshots.items():
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as output:
            json.dump(payload, output, ensure_ascii=False)
        Path(output.name).replace(directory / f"{day}.json")
        print(day, payload["amount"])


if __name__ == "__main__":
    main()
