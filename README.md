# embodied_kit

具身 Agent 开发包：把多种具身 agent 拆成六层通用零件，逻辑部分做源码融合，模型和仿真器做接口适配。
设计文档：[docs/DESIGN.html](docs/DESIGN.html)；各层与代码的对应：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

当前是路线图 **v0（接口与兼容）**。相关仓库都以 **git 子模块** 挂在仓库根目录（各自固定提交号），开发包只引用、不复制；
它们照旧在各自仓库里开发，maxinsights_sim_self 照旧直接用 g2_agent，本仓库叠在它们上面一层。

| 子模块 | GitHub 仓库 | 作用 |
|---|---|---|
| `g2_agent/` | yelin2026/g2_agent | G2 原子技能、导航、Agent2Act 启动器、配置 |
| `maxinsights_sim_self/` | yelin2026/evaluate_sim_bmk | 仿真评测（判定、批量评测、五层报告） |
| `create_bmk/` | yelin2026/generative-sim-bmk | 仿真 BMK 生成（布局、可行性、导出评测包） |
| `unitree_g1_loco/` | yelin2026/unitree_g1_loco | G1 运动控制（SONIC 等），G1 本体适配的依据 |
| `robot_team_skill/` | max-insights/robot-team-skill | 团队 skill。只登记与机器人有关的 g1-follow-person；cloud-lab-access、git-account-routing 是开发运维用的，不进 agent |
| `third_party/rax/` | yelin2026/rax（main） | RAX native 版（RoboDojo / BEHAVIOR，编码 agent 框架）+ 我们的改动；通用技能文档原地登记 |
| `third_party/rax-humanoid-arena/` | yelin2026/rax（humanoid-arena/container） | RAX HumanoidArena 版（G1 + SONIC，agent 在容器里） |
| `third_party/rax-humanoid-arena-dex1/` | yelin2026/rax（humanoid-dex1-gripper） | 同上，G1 换 Dex1 平行夹爪 |

yelin2026/rax 是上游 robot-agent-exploration/rax（Apache-2.0）的私有 fork：上游有更新时在 fork 里合并，
再由子模块同步跟进。RAX 的仿真运行时（`.local-runtime`，Isaac 环境与资产，数百 GB）不进 git，由 RAX 自己的 setup 脚本安装。

## 获取

```bash
git clone git@github.com:yelin2026/embodied_kit.git && cd embodied_kit
git submodule update --init          # 只拉上面八个，约 130 MB；robot_team_skill 需要 max-insights 组织的访问权限
```

不建议 `--recurse-submodules`：maxinsights_sim_self 和 create_bmk 自己还嵌套着 genie_sim_maxinsights、
evaluate_sim_bmk 等子模块，开发包的测试用不到；要在本仓库里直接跑评测时，再到对应子模块里 `git submodule update --init`。

## 目录

| 路径 | 内容 |
|---|---|
| `g2_agent/`、`maxinsights_sim_self/`、`create_bmk/`、`unitree_g1_loco/`、`robot_team_skill/` | 子模块（见上表） |
| `embodied_kit/core/` | 统一数据格式：RobotSpec、Action（含灵巧手关节级）、Observation、ToolSpec、ToolResult、TraceEvent；注册表 |
| `embodied_kit/embodiments/` | 机器人画像与规格（`specs/*.json` 由 URDF 生成）：智元 G2、宇树 G1 + Dex3；动作安全检查（限位、速度、维度、粒度） |
| `embodied_kit/tools/` | 工具规格与工具包：`g2`（从子模块里的原子技能代码生成 20 个工具，可转 MCP）；`g1_tasks`（G1 真机跟人行走 10 个工具，对应 g1.sh 子命令，会动的要现场确认） |
| `embodied_kit/gateway/` | 合约（只放行本会话工具与参数；`needs_confirmation` 的工具没有现场确认就拒绝）、去私有字段、预算、轨迹与技能日志统计 |
| `embodied_kit/knowledge/` | 技能文档目录：g2 robot-interface（由 `g2_agent/skills/instructions.py` 生成）；rax 通用技能和 robot_team_skill 的 g1-follow-person 从子模块原地登记（`scripts/build_skill_catalog.py`） |
| `embodied_kit/runtimes/` | 运行方式登记；`step_policy`（Agent2Act + 原子技能，即 A 轨）可运行，其余计划中 |
| `embodied_kit/recipes/` | 菜谱：一个 JSON = 运行方式 + 机器人 + 工具 + 技能文档 + 模型（含 g1_follow_person） |
| `embodied_kit/learning/` | 准入判据：仿真 N=50（不清追加到 100）、真机 N=20，Wilson 95% 下界 |
| `embodied_kit/upstream.py` | 上游位置：g2_agent 子模块（`EKIT_G2_AGENT` 可指向别的检出） |
| `scripts/` | 生成机器人规格、生成 g2 技能文档、生成技能目录、更新 / 同步子模块 |
| `third_party/licenses/rax/` | rax 的 LICENSE 与 NOTICE 副本 |

## 统一入口 ekit

在工作站上运行，按 [embodied_kit/envs/hosts.json](embodied_kit/envs/hosts.json) 把命令分发到对应机器和环境，不用自己切换镜像或 venv：

```bash
bin/ekit hosts                                   # 机器一览（devbox 空闲 GPU）
bin/ekit doctor [--host mm-dev4b] [--deep]       # 各机器的环境检查；--deep 再跑 sim_self 的 bmk.sh doctor
bin/ekit setup --host mm-dev4b                   # 把开发包（含子模块）同步到 devbox 并检查
bin/ekit test | bin/ekit g2 test                 # 开发包测试 / g2_agent 自己的测试
bin/ekit sim --host mm-dev4b -- status           # 整体调用 sim_self（BMK_SITE 自动设好）
bin/ekit bmk -- status projects/kosmo_teahouse.yaml   # 整体调用 create_bmk（bmkgen 环境）
bin/ekit g1 -- check                             # G1 跟人行走（只在操作员的 Mac 上）
bin/ekit pipeline bmk-eval --host mm-dev4b --package <评测包.tar.gz> --track A --filter '<任务正则>' --wait
bin/ekit sync-submodules [--push]                # 子模块跟进上游
```

任何命令加 `--dry-run` 只打印将要执行的命令。

**环境怎么分配**：轻量环境（开发包、g2_agent）和 bmkgen 环境（create_bmk）是 venv，各机器路径写在清单里；
仿真委托给 sim_self 的站点机制（`BMK_SITE`，devbox 上是宿主机模式），环境常驻，不按调用起停；
G1 真机从操作员的 Mac 运行。三台 devbox 共用 CPFS 上的同一套 venv 和开发包检出，`ekit setup` 同步一次即可。

**组合流水线 bmk-eval**：评测包（`--package`，或 `--project` 让 create_bmk 现场导出）→ 同步代码与评测包到 devbox →
sim_self 装包、起批（模型 agent，A 轨技能 / B 轨原子控制）→ 等批量结束（自动出五层报告）→ 按准入判据记结果到
`runs/pipelines/<时间>_bmk_eval.json`。评测包没有 sim_self 侧的参考解（参考解在 create_bmk 的 s8 里跑过），所以不接受参考解策略。

**子模块自动同步**：`scripts/sync_submodules.sh` 逐个把子模块拉到跟踪分支（main）最新，跑开发包测试，通过才前进、
不通过退回并记原因，然后提交；`--push` 推到 GitHub。工作站每天 07:30 自动跑一次（crontab），日志在 `runs/sync/`
和 `~/.cache/ekit_sync.log`。

## 与评测链的关系

maxinsights_sim_self 以它自己的子模块直接使用 g2_agent，create_bmk 经 evaluate_sim_bmk（= sim_self）调用评测，
A 轨评测不经过本仓库，**调用逻辑不变**。
`tests/test_contract.py` 检查开发包对 g2_agent 的假设（入口、参数、环境变量、文件约定、日志事件）仍成立，
以及 `runtimes/step_policy.build_launch` 与本仓库固定的 sim_self 子模块里的 episode 脚本一致。

注意：sim_self 自己也固定了 g2_agent 和 unitree_g1_loco 的提交号，评测用的是它固定的那个；
本仓库的 `g2_agent/` 可能与之不同，`scripts/update_submodule.sh` 发现不一致时会提示。
以后新的运行方式（编码 agent、Gemini-4 分层规划）需要接入评测时，再在 sim_self 里增加对应入口。

## 测试

```bash
python -m pytest -q                       # 开发包测试（tests/），不需要仿真 / GPU / Agent2Act
(cd g2_agent && python -m pytest -q)      # g2_agent 自己的测试
```

需要 numpy、scipy、pytest（工作站可用 `/home/yelin/codes/venvs/curobo_bmk/bin/python`）。
`embodied_kit` 的 core / embodiments / gateway / knowledge / learning 只依赖标准库。

## 更新子模块

日常由定时同步处理（见上）。要手动把某个子模块指到特定提交时，跑测试并提交新的提交号（g2_agent 会顺带重新生成 g2 技能文档）：

```bash
bash scripts/update_submodule.sh g2_agent              # 缺省更新到它 GitHub 上的 main
bash scripts/update_submodule.sh create_bmk <commit>   # 或指定提交号
```

只固定已推送到 GitHub 的提交；工作站上其他窗口还没推送的本地提交不进本仓库。

## 规则（沿用 g2_agent，评测口径的一部分）

技能不读真值、候选只在模型给的点附近展开、失败只说什么失败不说怎么改、技能不判任务成功。
新能力上架前必须过准入测试（`embodied_kit/learning/gate.py`）。
