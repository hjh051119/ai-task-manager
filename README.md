# AI 任务管理器 — WorkBuddy Skill

> 选题：AI实践场景清单 - 个人任务管理 / 自拟题目
> 作者：黄锦辉（数学2405班，嘉应学院）
> 日期：2026年7月

## 选题简介

本项目是一个面向大学生和知识工作者的 **AI 智能任务调度系统**，封装为 WorkBuddy Skill。
用户只需用自然语言描述任务（txt 文本或对话输入），AI 即可自动解析、调度、生成可视化报告，并根据实际执行情况动态调整后续安排。

**核心亮点：AI 不只是"套壳"**——实际耗时反馈后，系统自动修正预估偏差、重新排序、预警不可能完成的任务。这是传统 To-Do 工具无法实现的能力。

## 功能简介

### v1 基础能力
- 自然语言任务解析（支持 txt 自由文本 + 对话输入）
- 智能排序（逾期 > 截止日期 > 难度 > 耗时）
- 交互式 HTML 看板（仪表盘/添加/计划/导出）
- 风险预警（累积时间 vs 可用时间）
- 动态调整（完成反馈后重新调度）
- 多格式导出（JSON/CSV/Markdown）

### v2 新增能力
-   **任务依赖关系** — `depends_on` 字段 + 拓扑排序(Kahn)
-   **甘特图可视化** — SVG 时间轴 + 依赖箭头
-   **关键路径分析** — DAG 最长路径 DP 算法
-   **周视图日历** — 7天独立可用时间 + 固定时段
-   **.ics 日历导出** — Google Calendar / Outlook 兼容

## 仓库结构

```
ai-task-manager/
├── skill/                         # Skill 文件（v2 最新版）
│   ├── SKILL.md                   # 技能定义文件
│   ├── scripts/                   # Python 脚本
│   │   ├── main.py                # CLI 入口
│   │   ├── task_parser.py         # 数据解析与校验
│   │   ├── task_scheduler.py      # 调度引擎（含拓扑排序、关键路径）
│   │   └── report_generator.py    # 报告生成器（HTML/MD/CSV/ICS）
│   ├── references/                # 参考文档
│   │   ├── schedule_algorithm.md  # 调度算法详解
│   │   └── usage_guide.md         # 使用指南
│   └── assets/
│       └── report_template.html   # HTML 看板模板 v2
├── data/                          # 测试数据
│   ├── 任务清单_v1.txt            # v1 基础测试数据
│   └── 任务清单2~5.txt            # v2 含依赖测试数据
├── tests/                         # 测试记录与产出
│   ├── test_record.md             # 完整测试记录
│   ├── task_report_v1.html        # v1 报告产出
│   ├── task_report_v2.html        # v2 报告产出（含甘特图）
│   └── task_report1.ics           # 日历导出样例
├── iteration/                     # 迭代升级说明
│   └── iteration_log.md           # v1→v2 详细变更 + v3 方向
├── screenshots/                   # 测试截图
│   ├── screenshot_v1_dashboard.png
│   ├── screenshot_v2_gantt.png
│   └── ...
└── README.md                      # 本文件
```

## 使用方式

### 在 WorkBuddy 中安装

1. 将 `skill/` 目录打包为 zip 文件
2. 在 WorkBuddy 中导入该 zip 作为 Skill
3. 使用时说：**"帮我看看今天的任务"** 或提供 txt 任务文件

### 独立运行

```bash
cd skill/scripts
python main.py --help          # 查看帮助
python main.py tasks.json       # 运行调度
```

### 工作流示例

```
用户: "帮我看看我的任务" + 提供 任务清单.txt
  -> AI 解析任务，生成 HTML 看板
  -> 用户在 HTML 中点击"完成"输入实际耗时
  -> 导出 JSON/CSV/ICS
  -> 下次使用时提供 JSON 文件恢复数据
```

## 技术架构

| 组件 | 技术 |
|------|------|
| 调度算法 | 拓扑排序(Kahn) + 关键路径(DP) + 风险检测 |
| 前端看板 | 纯 HTML/CSS/JS，零依赖，自包含 |
| 报告生成 | Python 脚本（HTML/MD/CSV/ICS） |
| 数据格式 | JSON 持久化 |

## 迭代方向

详见 `iteration/iteration_log.md`，主要方向：
1. 多人协作任务分配
2. AI 智能预估修正（ML）
3. 番茄钟效率追踪
4. 通知提醒集成
5. 更多数据可视化
6. PWA 移动端支持
