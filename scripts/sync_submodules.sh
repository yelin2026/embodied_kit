#!/usr/bin/env bash
# 子模块跟进上游：逐个把子模块拉到它跟踪分支（.gitmodules 的 branch，缺省 main）的最新提交，跑开发包测试；
# 通过才保留新提交号，不通过就退回原提交并记下原因（一个模块失败不影响其他模块前进）。
# 有前进的模块就提交一次；--push 再推到 GitHub。定时任务用：bash scripts/sync_submodules.sh --push
# 只固定已推送到 GitHub 的提交；只更新顶层子模块，不递归。
set -uo pipefail
cd "$(dirname "$0")/.."
PUSH=0; [ "${1:-}" = --push ] && PUSH=1
PY=${PYTHON:-python3}
mkdir -p runs/sync
LOG=runs/sync/$(date +%Y%m%d_%H%M%S).log
exec > >(tee -a "$LOG") 2>&1
echo "== sync $(date '+%F %T') on $(hostname -s), kit $(git rev-parse --short HEAD)"

if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "working tree has local changes; not syncing (commit or stash them first)"; exit 2
fi
git pull -q --ff-only || { echo "kit main cannot fast-forward from origin; not syncing"; exit 2; }
git submodule update --init -q

moved=(); failed=()
while read -r key path; do
  name=${key#submodule.}; name=${name%.path}
  branch=$(git config -f .gitmodules --get "submodule.$name.branch" || echo main)
  old=$(git -C "$path" rev-parse HEAD)
  # 不递归：子模块自己的子模块（如 sim_self/g2_agent）不在这里拉，拉了还可能因对方固定的提交不在远端而整体失败
  if ! git -C "$path" fetch -q --no-recurse-submodules origin "$branch"; then failed+=("$name: fetch failed"); continue; fi
  new=$(git -C "$path" rev-parse FETCH_HEAD)
  [ "$old" = "$new" ] && { echo "-- $name up to date (${old:0:7})"; continue; }
  echo "-- $name ${old:0:7} -> ${new:0:7} ($(git -C "$path" rev-list --count "$old..$new" 2>/dev/null || echo ?) commits)"
  git -C "$path" checkout -q "$new"
  [ "$name" = g2_agent ] && "$PY" scripts/gen_g2_skill_doc.py >/dev/null
  "$PY" scripts/build_skill_catalog.py >/dev/null          # 子模块里的技能文档可能增删
  if "$PY" -m pytest -q -x >"runs/sync/pytest_$name.log" 2>&1; then
    git add "$path" embodied_kit/knowledge/skills/g2 embodied_kit/knowledge/catalog.json
    moved+=("$name ${new:0:7}")
    echo "   tests pass: keep ${new:0:7}"
  else
    echo "   tests FAIL: stay at ${old:0:7} (runs/sync/pytest_$name.log):"
    tail -5 "runs/sync/pytest_$name.log" | sed 's/^/     /'
    git -C "$path" checkout -q "$old"
    git checkout -q -- embodied_kit/knowledge/skills/g2 embodied_kit/knowledge/catalog.json
    failed+=("$name ${new:0:7}: tests fail")
  fi
done < <(git config -f .gitmodules --get-regexp 'submodule\..*\.path')

# sim_self 自己也固定了 g2_agent / unitree_g1_loco：不一致时提示（评测用 sim_self 固定的那个）
for s in g2_agent unitree_g1_loco; do
  ours=$(git -C "$s" rev-parse --short HEAD 2>/dev/null); theirs=$(git -C maxinsights_sim_self rev-parse --short "HEAD:$s" 2>/dev/null)
  [ -n "$ours" ] && [ -n "$theirs" ] && [ "$ours" != "$theirs" ] && echo "note: $s at $ours here, $theirs inside maxinsights_sim_self"
done

if [ ${#moved[@]} -gt 0 ]; then
  git commit -q -m "子模块同步：${moved[*]}" -m "自动同步（scripts/sync_submodules.sh），开发包测试通过才前进。${failed[*]:+未前进：${failed[*]}}"
  echo "committed $(git rev-parse --short HEAD): ${moved[*]}"
  if [ $PUSH = 1 ]; then git push -q origin HEAD:main && echo "pushed"; fi
else
  echo "nothing moved"
fi
[ ${#failed[@]} -gt 0 ] && { echo "not moved: ${failed[*]}"; exit 1; }
exit 0
