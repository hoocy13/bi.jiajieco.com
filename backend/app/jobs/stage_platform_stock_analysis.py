"""Validate a downloaded BSCM report and publish it to the Worker inbox."""

import argparse
from datetime import date, timedelta
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from app.services.platform_stock_analysis import read_export


RETAIN_REPORTS = 7


def stage(report: Path, inbox: Path, end: date) -> None:
    expected = {(end - timedelta(days=offset)).isoformat() for offset in range(4)}
    inbox.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=inbox) as temporary:
        staged = Path(temporary) / "report.xlsx"
        copyfile(report, staged)
        if read_export(staged).keys() != expected:
            raise ValueError("报表统计日期与预期的连续四天不一致")
        staged.replace(inbox / f"{end}.xlsx")
    reports = []
    for candidate in inbox.glob("????-??-??.xlsx"):
        if not candidate.is_file() or candidate.is_symlink():
            continue
        try:
            report_date = date.fromisoformat(candidate.stem)
        except ValueError:
            continue
        reports.append((report_date, candidate))
    for _, old_report in sorted(reports, reverse=True)[RETAIN_REPORTS:]:
        old_report.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("inbox", type=Path)
    parser.add_argument("end", type=date.fromisoformat)
    args = parser.parse_args()
    stage(args.report, args.inbox, args.end)
