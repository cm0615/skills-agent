#!/usr/bin/env bash
# 스킬과 서브에이전트를 읽기 전용으로 검토한다.
# 보고서는 작업 요약(없으면 화면)에 쓰고, 심각도 '높음'이 있으면 실패로 끝낸다.
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
out="$(mktemp)"
trap 'rm -f "$out"' EXIT

schema='{"type":"object","properties":{"report":{"type":"string","description":"한국어 마크다운 보고서 전문"},"high":{"type":"integer","minimum":0},"medium":{"type":"integer","minimum":0},"low":{"type":"integer","minimum":0}},"required":["report","high","medium","low"],"additionalProperties":false}'

if ! claude -p \
  --restricted --strict-mcp-config \
  --tools "Read,Grep,Glob" \
  --allowedTools "Read,Grep,Glob" \
  --permission-mode dontAsk \
  --output-format json \
  --json-schema "$schema" \
  < .github/prompts/review-claude-config.md > "$out"; then
  echo "Claude 실행 실패:" >&2
  cat "$out" >&2
  exit 1
fi

node - "$out" <<'JS'
const fs = require("fs");
const res = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const r = res.structured_output;
if (res.is_error || !r) {
  console.error("검토 결과를 받지 못했습니다:", res.result || res.subtype);
  process.exit(1);
}
const counts = `높음 ${r.high} · 중간 ${r.medium} · 낮음 ${r.low}`;
const text = `# 스킬·서브에이전트 검토 결과\n\n**${counts}**\n\n${r.report}\n`;
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, text);
else console.log(text);
console.log(counts);
if (r.high > 0) {
  console.log(`::error::심각도 높음 ${r.high}건이 있습니다. 작업 요약의 보고서를 확인하세요.`);
  process.exitCode = 1;
}
JS
