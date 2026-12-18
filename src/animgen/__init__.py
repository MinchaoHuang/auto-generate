"""animgen：Infinity Elements 人形动作量产工具链。

不调用任何大模型 API。判断类工作（写 spec、看图排序、决定下一步、写特效）由运行本仓库的
agent 会话完成，做法在 .agents/skills/；这里只有 agent 调用的确定性工具：
- steps.py           命令行各步骤（context / preview / rank / pick / check）
- tools/             生成器（Mixamo 检索等）、重定向、硬指标、Studio MCP 客户端、动作库
- 仓库根目录 studio/  Studio 端 Luau
- 仓库根目录 library/ 动作库、spec 范例、姿势库、rubric、特效模板
"""

__version__ = "0.0.1"
