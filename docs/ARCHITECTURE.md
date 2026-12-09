# 架构与代码对应

设计全文见 [DESIGN.html](DESIGN.html)。本文只列每一层在代码里的位置和 v0 的完成状态。

| 层 | 代码 | v0 状态 |
|---|---|---|
| L1 机器人与环境 | `embodied_kit/core/schemas.py`、`embodied_kit/embodiments/` | RobotSpec / Action / Observation 定稿；G2、G1 + Dex3 规格由 URDF 生成；动作安全检查。EnvAdapter 与拉/推桥在 v1 |
| L2 工具 + 网关 | `embodied_kit/tools/`、`embodied_kit/gateway/` | ToolSpec、g2 工具包（20 个，可转 MCP）、g1_tasks 工具包（G1 跟人行走，会动的要现场确认）、合约、去私有字段、预算、轨迹 |
| L3 知识与记忆 | `embodied_kit/knowledge/` | 技能文档目录；g2 robot-interface（与 A 轨提示词逐字一致）；rax 通用技能原样引入（渲染在 v1）；robot_team_skill 的 g1-follow-person 原地登记 |
| L4 大脑 | `embodied_kit/runtimes/` | step_policy 可运行（Agent2Act，即 A 轨）；coding_agent、controller（v1），hierarchical、vla_only（v2）已登记 |
| L5 学习闭环 | `embodied_kit/learning/` | 准入判据；探索 / 提炼 / 上架在 v3 |
| L6 评测与数据 | 外部：maxinsights_sim_self、create_bmk | sim_self 直接以子模块使用 g2_agent，调用逻辑不变；契约测试守护开发包对 g2_agent 的假设 |
| 上游仓库 | 子模块 `g2_agent/`、`maxinsights_sim_self/`、`create_bmk/`、`unitree_g1_loco/`、`robot_team_skill/`，第三方 `third_party/rax*`（yelin2026/rax 私有 fork 的三个分支）（各自固定提交号） | 照旧在各自仓库开发；`scripts/update_submodule.sh <名字>` 更新提交号 |
| 菜谱 | `embodied_kit/recipes/` | A 轨 Gemini 4 / Opus 5.5（可运行）；Gemini-4 分层、rax 编码 agent（计划中） |

## 环境与跨模块调用

| 部分 | 代码 | 作用 |
|---|---|---|
| 环境清单 | `embodied_kit/envs/hosts.json` | 机器（工作站、mm-dev4 / 4b / 8）、环境家族（light、bmkgen、sim、operator）在各机器上的位置、仿真站点、嵌套子模块 |
| 分发 | `embodied_kit/envs/__init__.py` | 本机直接执行，其他机器经 ssh（目录、环境变量在远端设置）；dry-run 只打印 |
| 统一入口 | `embodied_kit/cli.py`、`bin/ekit` | hosts / doctor / setup / test / sim / bmk / g2 / g1 / pipeline / sync-submodules |
| 组合流水线 | `embodied_kit/pipelines/bmk_eval.py` | create_bmk 评测包 → sim_self 评测 → 准入判定；模块之间只靠文件与命令行衔接 |
| 子模块同步 | `scripts/sync_submodules.sh` | 每个子模块测试通过才前进，失败退回；工作站 crontab 每天 07:30 |

环境家族：light（开发包、g2_agent，venv）、bmkgen（create_bmk，venv）、sim（sim_self 站点机制：devbox 宿主机模式 /
容器模式，常驻）、operator（G1 真机，操作员 Mac）。重环境不由开发包起停，开发包只负责把命令送到对的机器和入口。

## 统一动作接口

一个 `Action` 由若干部件指令组成，部件与粒度由 RobotSpec 声明：

| 指令 | 粒度 | 适用部件 |
|---|---|---|
| `JointTargets` | 关节级（动作块，每行一个控制步；可带逐关节力上限） | 手臂、灵巧手（Dex3 每只 7 关节）、腰 / 躯干、头 |
| `EefPose` | 语义级 | 手臂 |
| `HandCommand` | 语义级（open / close / pinch / power / lateral + 力度档） | 灵巧手 |
| `GripperCommand` | 语义级（closure 0..1） | 平行夹爪 / Dex1 |
| `BaseCommand` | 语义级（velocity / delta / goal） | 底盘、人形腿（步行交给 SONIC） |
| `PostureCommand` | 语义级（预设或姿态量） | 腰 / 躯干 / 腿 |

所有指令下发前过 `embodiments/safety.check_action`：未知部件、维度、非有限值、粒度不支持一律拒绝；
位置越限可拒绝或夹到限位；相邻行速度超过 URDF 上限记违规（不夹，交上层重规划）。

## 新增一种机器人

1. 在 `embodied_kit/embodiments/profiles.py` 写画像（部件按关节名正则划分、粒度、语义指令、相机、控制频率，并注明出处）。
2. `python scripts/extract_robot_spec.py --robot <名字> --urdf <路径>` 生成 `specs/<名字>.json`。
3. 写本体适配器（v1 的 EnvAdapter）和必要的本体专属工具包。

## 依赖与环境

主进程只用标准库（g2 工具包需要 numpy / scipy）。模型和仿真器在各自进程或容器里运行，经适配器接入，不统一依赖。
上游来源：g2_agent 以子模块固定提交号；rax 技能原样引入，提交号见 `dependencies.lock.json`。
