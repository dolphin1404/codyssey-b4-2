#!/usr/bin/env bash
# 사용법: bash monitor.sh PID [간격(초)]
set -euo pipefail
export LC_ALL=C
pid=${1:?PID가 필요합니다}
interval=${2:-1}
[[ "$pid" =~ ^[0-9]+$ && "$pid" -gt 1 ]] || { echo '올바른 PID를 입력하세요' >&2; exit 2; }
[[ "$interval" =~ ^[0-9]+([.][0-9]+)?$ ]] || { echo '간격은 양수여야 합니다' >&2; exit 2; }
awk -v value="$interval" 'BEGIN {exit !(value > 0)}' || exit 2
clock_ticks=$(getconf CLK_TCK)
initial_start=
previous_ticks=
previous_uptime=
printf 'timestamp,pid,cpu_percent,mem_percent,rss_kib,threads,state,elapsed_seconds,cpu_interval_percent\n'
while IFS= read -r proc_stat 2>/dev/null < "/proc/$pid/stat"; do
    # comm은 공백이나 괄호를 포함할 수 있으므로 마지막 닫는 괄호 뒤부터 읽는다.
    read -ra fields <<< "${proc_stat##*) }"
    start_ticks=${fields[19]}
    initial_start=${initial_start:-$start_ticks}
    [[ "$start_ticks" == "$initial_start" ]] || break
    ticks=$((fields[11] + fields[12]))
    read -r uptime _ < /proc/uptime
    sample=$(ps -p "$pid" -o pid=,%cpu=,%mem=,rss=,nlwp=,stat=,etimes=) || break
    [[ -n "$sample" ]] || break
    printf '%s %s\n' "$(date -u +%FT%T.%3NZ)" "$sample" |
        awk -v ticks="$ticks" -v previous_ticks="$previous_ticks" -v uptime="$uptime" \
            -v previous_uptime="$previous_uptime" -v hz="$clock_ticks" '
            BEGIN { OFS = "," }
            {
                interval_cpu = ""
                if (previous_ticks != "" && uptime > previous_uptime)
                    interval_cpu = sprintf("%.2f", 100 * (ticks - previous_ticks) / hz / (uptime - previous_uptime))
                $1 = $1
                print $0, interval_cpu
            }'
    previous_ticks=$ticks
    previous_uptime=$uptime
    sleep "$interval"
done
