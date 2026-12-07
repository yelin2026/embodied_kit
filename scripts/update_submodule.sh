#!/usr/bin/env bash
# 把一个子模块指到新提交（缺省它自己 GitHub 上的 main），跑测试，提交新的提交号。
#   bash scripts/update_submodule.sh <g2_agent|maxinsights_sim_self|create_bmk|unitree_g1_loco> [<commit>]
# g2_agent 更新后会重新生成 g2 技能文档。只更新顶层子模块，不递归拉取它们各自的子模块。
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=${1:?usage: update_submodule.sh <name> [commit]}
TARGET=${2:-}
git config -f .gitmodules --get "submodule.$NAME.path" >/dev/null || { echo "no submodule $NAME"; exit 2; }
git submodule update --init "$NAME"
git -C "$NAME" fetch -q origin
if [ -z "$TARGET" ]; then
  TARGET=origin/main
fi
git -C "$NAME" checkout -q "$TARGET"
NEW=$(git -C "$NAME" rev-parse --short HEAD)
PY=${PYTHON:-python3}
if [ "$NAME" = g2_agent ]; then
  "$PY" scripts/gen_g2_skill_doc.py
  git add embodied_kit/knowledge/skills/g2
fi
"$PY" -m pytest -q
# sim_self 自己也固定了一个 g2_agent / unitree_g1_loco：两边不一致时提示（评测用的是 sim_self 固定的那个）
if git -C maxinsights_sim_self rev-parse HEAD >/dev/null 2>&1; then
  for s in g2_agent unitree_g1_loco; do
    ours=$(git rev-parse --short "HEAD:$s" 2>/dev/null || true)
    [ "$NAME" = "$s" ] && ours=$NEW
    theirs=$(git -C maxinsights_sim_self rev-parse --short "HEAD:$s" 2>/dev/null || true)
    if [ -n "$ours" ] && [ -n "$theirs" ] && [ "$ours" != "$theirs" ]; then
      echo "note: $s pinned at $ours here, at $theirs inside maxinsights_sim_self (evaluations use $theirs)"
    fi
  done
fi
git add "$NAME"
if git diff --cached --quiet; then
  echo "$NAME already at $NEW"
else
  git commit -q -m "$NAME 子模块更新到 $NEW"
  echo "committed: $NAME -> $NEW"
fi
