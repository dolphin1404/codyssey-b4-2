#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
사용법: bash demo.sh [케이스] [관측 시간(초)]
기본값: oom-before, 60초
케이스: oom-before, oom-after, cpu-before, cpu-after, deadlock-before, deadlock-after
준비만: bash demo.sh prepare
예시:   bash demo.sh deadlock-before 30
EOF
}

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

scenario=${1:-oom-before}
seconds=${2:-60}
case "$scenario" in
    -h|--help) usage; exit 0 ;;
    prepare|oom-before|oom-after|cpu-before|cpu-after|deadlock-before|deadlock-after) ;;
    *) usage >&2; exit 2 ;;
esac
if [[ $# -gt 2 || ( "$scenario" == prepare && $# -gt 1 ) ||
      ! "$seconds" =~ ^[1-9][0-9]{0,2}$ || "$seconds" -lt 5 || "$seconds" -gt 300 ]]; then
    usage >&2
    exit 2
fi

root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
vendor="$root/vendor"
image=python:3.11-slim
archive_url=https://raw.githubusercontent.com/MetaStudy999/codyssey-ai-team-tools-linux-diagnostics/c63ffecefe53de57eb2a83cba88792a1f3d97110/agent-app-leak.zip

command -v docker >/dev/null || fail 'docker 명령을 찾을 수 없습니다. 맥에서는 OrbStack을 열고 새 터미널에서 다시 실행하세요.'
docker_cmd=(docker)
if [[ $(uname -s) == Darwin && -z ${DOCKER_CONTEXT:-} && -z ${DOCKER_HOST:-} ]] &&
    docker context inspect orbstack >/dev/null 2>&1; then
    docker_cmd+=(--context orbstack)
fi
architecture=$("${docker_cmd[@]}" info --format '{{.Architecture}}') ||
    fail '컨테이너 엔진에 연결할 수 없습니다. OrbStack이 켜졌는지 확인한 뒤 다시 실행하세요.'

case "$architecture" in
    arm64|aarch64)
        image_arch=arm64
        filename=agent-leak-app-arm64
        expected_sha=2edd8eb1b6ae40ac611afe880b864f0399ff0977bfd72d9d0fd98aa41ca6d1ff
        ;;
    amd64|x86_64)
        image_arch=amd64
        filename=agent-leak-app-x86
        expected_sha=7e0a19cfa80ece6b547a5008273661f0d4d71e526e96b51e0d0f341dd1bb3e40
        ;;
    *) fail "이 실습에 제공된 실행 파일이 없는 아키텍처입니다. $architecture" ;;
esac

verify_binary() {
    local digest
    digest=$(shasum -a 256 < "$1") || return 1
    [[ ${digest%% *} == "$expected_sha" ]]
}

mkdir -p "$vendor"
binary="$vendor/$filename"
if [[ ! -f "$binary" ]]; then
    staging=$(mktemp -d "$vendor/.demo.XXXXXX")
    trap 'rm -rf -- "$staging"' EXIT
    if [[ -f "$root/$filename" ]]; then
        cp "$root/$filename" "$staging/$filename"
    elif [[ -f "$HOME/Downloads/$filename" ]]; then
        cp "$HOME/Downloads/$filename" "$staging/$filename"
    else
        archive=
        for candidate in "$root/agent-app-leak.zip" "$vendor/agent-app-leak.zip" \
            "$HOME/Downloads/agent-app-leak.zip" /tmp/agent-app-leak.zip; do
            if [[ -f "$candidate" ]]; then
                archive=$candidate
                break
            fi
        done
        if [[ -z "$archive" ]]; then
            archive="$staging/agent-app-leak.zip"
            printf '%s\n' '미션 실행 파일을 준비합니다. 최초 한 번 ZIP을 다운로드합니다.'
            curl --fail --location --retry 2 --proto '=https' "$archive_url" -o "$archive"
        fi
        unzip -jo "$archive" "$filename" -d "$staging" ||
            fail "ZIP에서 $filename 파일을 꺼내지 못했습니다. 첨부 ZIP을 확인해주세요. $archive"
    fi
    verify_binary "$staging/$filename" || fail "미션 파일의 SHA-256이 공개된 값과 다릅니다. $filename"
    chmod +x "$staging/$filename"
    mv "$staging/$filename" "$binary"
else
    verify_binary "$binary" || fail "미션 파일의 SHA-256이 공개된 값과 다릅니다. $binary"
    if [[ ! -x "$binary" ]]; then
        chmod +x "$binary"
    fi
fi

platform="linux/$image_arch"
cached_arch=$("${docker_cmd[@]}" image inspect --format '{{.Architecture}}' "$image" 2>/dev/null || true)
if [[ "$cached_arch" != "$image_arch" ]]; then
    printf 'Linux 시연 이미지를 준비합니다. %s (%s)\n' "$image" "$platform"
    "${docker_cmd[@]}" pull --platform "$platform" "$image"
fi
if [[ "$scenario" == prepare ]]; then
    printf '준비 완료. bash demo.sh 로 첫 시연을 시작하세요.\n'
    exit 0
fi

mkdir -p "$root/evidence/demo"
output=$(mktemp -d "$root/evidence/demo/$(date -u +%Y%m%dT%H%M%SZ)-$scenario.XXXXXX")
printf '시연 %s, 최대 %s초 관측. 로그 파일 %s/demo.log\n' "$scenario" "$seconds" "$output"

"${docker_cmd[@]}" run --rm --platform "$platform" \
    --user 1000:1000 --network none --memory 768m --memory-swap 768m --cpus 1 --pids-limit 128 \
    --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,exec,nosuid,size=128m \
    --tmpfs /work:rw,nosuid,nodev,size=16m,uid=1000,gid=1000,mode=0700 \
    --mount "type=bind,src=$binary,dst=/opt/agent,readonly" \
    --mount "type=bind,src=$root/demo_runner.py,dst=/opt/demo_runner.py,readonly" \
    --mount "type=bind,src=$root/run_case.py,dst=/opt/run_case.py,readonly" \
    "$image" python3 -u -B /opt/demo_runner.py "$scenario" "$seconds" 2>&1 | tee "$output/demo.log"
