"""具身 Agent 开发包（embodied_kit）。

六层：机器人与环境（core + embodiments）、工具 + 网关（tools、gateway）、知识与记忆（knowledge）、
大脑（runtimes）、学习闭环（learning）、评测与数据（由 maxinsights_sim_self / create_bmk 提供，经兼容入口调用）。
设计文档：docs/DESIGN.html；各层与代码的对应：docs/ARCHITECTURE.md。

主进程只依赖 Python 标准库（g2 工具包另需 numpy / scipy）；模型与仿真器在各自进程里运行，经适配器接入。
"""

__version__ = "0.1.0"
