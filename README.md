# embodied_kit

具身 Agent 开发包：把多种具身 agent 拆成六层通用零件，逻辑部分做源码融合，模型和仿真器做接口适配。
设计文档：[docs/DESIGN.html](docs/DESIGN.html)；各层与代码的对应：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

当前是路线图 **v0（接口与兼容）**。g2_agent 以 **git 子模块** 挂在 `g2_agent/`（固定提交号），开发包只引用、不复制：
g2 的技能与导航照旧在 g2_agent 仓库里开发，maxinsights_sim_self 照旧直接用 g2_agent，本仓库叠在它上面一层。

## 获取

```bash
git clone --recurse-submodules git@github.com:yelin2026/embodied_kit.git
# 已克隆但没有子模块：
git submodule update --init
```

## 目录

| 路径 | 内容 |
|---|---|
| `g2_agent/` | 子模块：g2 原子技能、导航、Agent2Act 启动器、配置（[yelin2026/g2_agent](https://github.com/yelin2026/g2_agent)） |
| `embodied_kit/core/` | 统一数据格式：RobotSpec、Action（含灵巧手关节级）、Observation、ToolSpec、ToolResult、TraceEvent；注册表 |
| `embodied_kit/embodiments/` | 机器人画像与规格（`specs/*.json` 由 URDF 生成）：智元 G2、宇树 G1 + Dex3；动作安全检查（限位、速度、维度、粒度） |
| `embodied_kit/tools/` | 工具规格与工具包；`g2` 包从子模块里的原子技能代码生成 20 个工具（可转 MCP） |
| `embodied_kit/gateway/` | 合约（只放行本会话工具与参数）、去私有字段、预算、轨迹与技能日志统计 |
| `embodied_kit/knowledge/` | 技能文档目录：g2 robot-interface（由 `g2_agent/skills/instructions.py` 生成）+ rax 通用技能（Apache-2.0） |
| `embodied_kit/runtimes/` | 运行方式登记；`step_policy`（Agent2Act + 原子技能，即 A 轨）可运行，其余计划中 |
| `embodied_kit/recipes/` | 菜谱：一个 JSON = 运行方式 + 机器人 + 工具 + 技能文档 + 模型 |
| `embodied_kit/learning/` | 准入判据：仿真 N=50（不清追加到 100）、真机 N=20，Wilson 95% 下界 |
| `embodied_kit/upstream.py` | 上游位置：g2_agent 子模块（`EKIT_G2_AGENT` 可指向别的检出） |
| `scripts/` | 生成机器人规格、生成 g2 技能文档、引入 rax 技能、更新 g2_agent 子模块 |
| `third_party/rax/` | rax 的 LICENSE 与 NOTICE |

## 与评测链的关系

maxinsights_sim_self 以子模块直接使用 g2_agent，A 轨评测不经过本仓库，**调用逻辑不变**。
`tests/test_contract.py` 检查开发包对 g2_agent 的假设（入口、参数、环境变量、文件约定、日志事件）仍成立，
以及 `runtimes/step_policy.build_launch` 与 sim_self 的 episode 脚本一致。
以后新的运行方式（编码 agent、Gemini-4 分层规划）需要接入评测时，再在 sim_self 里增加对应入口。

## 测试

```bash
python -m pytest -q                       # 开发包测试（tests/），不需要仿真 / GPU / Agent2Act
(cd g2_agent && python -m pytest -q)      # g2_agent 自己的测试
```

需要 numpy、scipy、pytest（工作站可用 `/home/yelin/codes/venvs/curobo_bmk/bin/python`）。
`embodied_kit` 的 core / embodiments / gateway / knowledge / learning 只依赖标准库。

## 更新 g2_agent

g2_agent 有新提交时，把子模块指到新提交，重新生成 g2 技能文档并跑测试：

```bash
bash scripts/update_g2_agent.sh            # 默认 origin/main；也可给提交号：bash scripts/update_g2_agent.sh <commit>
```

## 规则（沿用 g2_agent，评测口径的一部分）

技能不读真值、候选只在模型给的点附近展开、失败只说什么失败不说怎么改、技能不判任务成功。
新能力上架前必须过准入测试（`embodied_kit/learning/gate.py`）。
