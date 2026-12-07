#!/usr/bin/env bash
# 把 g2_agent 子模块指到新提交（缺省 origin/main），重新生成 g2 技能文档，跑测试，提交新的子模块提交号。
#   bash scripts/update_g2_agent.sh [<commit>]
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=${1:-origin/main}
git submodule update --init g2_agent
git -C g2_agent fetch -q origin
git -C g2_agent checkout -q "$TARGET"
NEW=$(git -C g2_agent rev-parse --short HEAD)
PY=${PYTHON:-python3}
"$PY" scripts/gen_g2_skill_doc.py
"$PY" -m pytest -q
git add g2_agent embodied_kit/knowledge/skills/g2
if git diff --cached --quiet; then
  echo "g2_agent already at $NEW"
else
  git commit -q -m "g2_agent 子模块更新到 $NEW；g2 技能文档随之重新生成"
  echo "committed: g2_agent -> $NEW"
fi
