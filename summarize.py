"""monitor.sh의 실제 CSV를 요약한다. ps %CPU는 생존 시간 평균이다."""

import argparse
import csv
from pathlib import Path


def summarize(path):
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        return "관측 샘플 없음"
    rss = [int(row["rss_kib"]) for row in rows]
    cpu = [float(row["cpu_percent"]) for row in rows]
    return (f"샘플 {len(rows)}개\n"
            f"RSS: {rss[0]} -> {rss[-1]} KiB (최대 {max(rss)} KiB)\n"
            f"ps 평균 CPU: 최소 {min(cpu):.1f}% / 최대 {max(cpu):.1f}%\n"
            f"구간: {rows[0]['timestamp']} ~ {rows[-1]['timestamp']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("monitor_csv", type=Path)
    args = parser.parse_args()
    print(summarize(args.monitor_csv))
