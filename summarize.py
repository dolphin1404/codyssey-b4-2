"""monitor.sh의 실제 CSV를 요약한다. ps %CPU는 생존 시간 평균이다."""

import argparse
import csv
from datetime import datetime
from pathlib import Path


def summarize(path):
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        return "관측 샘플 없음"
    rss = [int(row["rss_kib"]) for row in rows]
    cpu = [float(row["cpu_percent"]) for row in rows]
    interval_cpu = [float(row["cpu_interval_percent"]) for row in rows
                    if row.get("cpu_interval_percent")]
    first, last = rows[0]["timestamp"], rows[-1]["timestamp"]
    duration = (datetime.fromisoformat(last.replace("Z", "+00:00")) -
                datetime.fromisoformat(first.replace("Z", "+00:00"))).total_seconds()
    lines = [
        f"PID {rows[0]['pid']}, 샘플 {len(rows)}개",
        f"RSS: {rss[0]} -> {rss[-1]} KiB (최대 {max(rss)} KiB)",
        f"ps 수명 평균 CPU: 최소 {min(cpu):.1f}% / 최대 {max(cpu):.1f}%",
        f"구간: {first} ~ {last} ({duration:.3f}초)",
    ]
    if duration > 0:
        lines.append(f"첫·마지막 표본 사이 평균 RSS 변화: {(rss[-1] - rss[0]) / duration:+.1f} KiB/s")
    if interval_cpu:
        lines.append(f"OS 구간 CPU: 최소 {min(interval_cpu):.2f}% / 최대 {max(interval_cpu):.2f}%")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("monitor_csv", type=Path)
    args = parser.parse_args()
    print(summarize(args.monitor_csv))
