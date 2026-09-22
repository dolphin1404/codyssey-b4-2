#!/usr/bin/env bash
# 사용법: bash monitor.sh PID [간격(초)]
set -euo pipefail
pid=${1:?PID가 필요합니다}
interval=${2:-1}
[[ "$pid" =~ ^[0-9]+$ && "$pid" -gt 1 ]] || { echo '올바른 PID를 입력하세요' >&2; exit 2; }
[[ "$interval" =~ ^[0-9]+([.][0-9]+)?$ ]] || { echo '간격은 양수여야 합니다' >&2; exit 2; }
awk -v value="$interval" 'BEGIN {exit !(value > 0)}' || exit 2
printf 'timestamp,pid,cpu_percent,mem_percent,rss_kib,threads,state,elapsed_seconds\n'
while kill -0 "$pid" 2>/dev/null; do
    sample=$(ps -p "$pid" -o pid=,%cpu=,%mem=,rss=,nlwp=,stat=,etimes=) || break
    [[ -n "$sample" ]] || break
    printf '%s %s\n' "$(date -u +%FT%TZ)" "$sample" | awk '{$1=$1; gsub(/ +/, ","); print}'
    sleep "$interval"
done
