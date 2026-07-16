#!/usr/bin/env python3
"""
AI 任务管理器 — 报告生成器 v2
生成 HTML 交互式看板 + Markdown 文档 + Excel 备份 + .ics 日历文件

v2 新增：
- 甘特图数据嵌入
- 关键路径信息
- .ics 日历导出
"""

import json
from pathlib import Path
from datetime import datetime, date, timedelta


def generate_html_report(analysis: dict, data: dict, template_path: str) -> str:
    """
    基于模板生成完整的 HTML 交互看板。
    将任务数据和调度结果嵌入模板中。
    
    v2: 嵌入甘特图数据和关键路径
    """
    template = Path(template_path)
    if not template.exists():
        raise FileNotFoundError(f"HTML 模板不存在: {template_path}")

    html = template.read_text(encoding="utf-8")

    # 嵌入数据
    embedded_data = {
        "tasks": data["tasks"],
        "analysis": analysis,
        "settings": data.get("settings", {"daily_available_hours": 5.0}),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    data_json = json.dumps(embedded_data, ensure_ascii=False)

    # 替换模板中的占位符
    html = html.replace("__TASK_DATA__", data_json)
    html = html.replace("__GENERATED_AT__", embedded_data["generated_at"])

    return html


def generate_markdown_report(analysis: dict, data: dict) -> str:
    """生成 Markdown 格式的任务报告
    
    v2: 增加依赖关系、关键路径展示
    """
    stats = analysis["stats"]
    today_rec = analysis["today_recommendation"]
    settings = data.get("settings", {})

    lines = []
    lines.append("# AI 任务管理器 — 任务报告 v2")
    lines.append(f"\n> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    
    # 每日时间设置
    if settings.get("weekly_schedule"):
        lines.append(f"> 周视图日历模式已启用\n")
    else:
        lines.append(f"> 每日可用时间：{settings.get('daily_available_hours', 5)} 小时\n")

    # 统计概览
    lines.append("## 统计概览\n")
    lines.append("| 指标 | 数值 |")
    lines.append("|------|------|")
    lines.append(f"| 总任务数 | {stats['total']} |")
    lines.append(f"| 已完成 | {stats['completed']} |")
    lines.append(f"| 待完成 | {stats['pending']} |")
    lines.append(f"| 逾期 | {stats['overdue']} |")
    lines.append(f"| 临期 (<=2天) | {stats['urgent']} |")
    lines.append(f"| 充裕 (>2天) | {stats['safe']} |")
    lines.append(f"| 不可能完成 | {stats['impossible']} |")
    lines.append(f"| 完成率 | {stats['completion_rate']}% |")
    lines.append(f"| 总预计耗时 | {stats['total_estimated_hours']}h |")
    lines.append(f"| 总实际耗时 | {stats['total_actual_hours']}h |")

    # 关键路径
    critical = analysis.get("critical_path", {})
    if critical and critical.get("path"):
        lines.append(f"\n## 关键路径分析\n")
        lines.append(f"> 关键路径总耗时: **{critical['total_hours']}h**")
        lines.append(f"> 此路径上的任务如果延期，将导致整个项目延期。\n")
        for i, t in enumerate(critical["path"], 1):
            lines.append(f"{i}. **{t['name']}** ({t['estimated_hours']}h, 截止 {t['deadline']})")
            if i < len(critical["path"]):
                lines.append(f"   -> 依赖 ->")

    # 被阻塞的任务
    blocked = _get_blocked_info(data["tasks"])
    if blocked:
        lines.append(f"\n## 被阻塞的任务（依赖未满足）\n")
        for b in blocked:
            lines.append(f"- **{b['task']['name']}** — 等待: {', '.join(b['unmet'])}")

    # 今日推荐
    if today_rec:
        lines.append(f"\n## 今日推荐：先做这个！\n")
        urgency = today_rec.get("urgency", "")
        emoji = "黄" if urgency == "临期" else "绿"
        lines.append(f"> ### {emoji} **{today_rec['name']}**")
        lines.append(f"> - 截止日期：**{today_rec['deadline']}**")
        lines.append(f"> - 预计耗时：**{today_rec['estimated_hours']} 小时**")
        lines.append(f"> - 难度：**{today_rec.get('difficulty', '中等')}**")
        lines.append(f"> - 状态：**{urgency}**")
        deps = today_rec.get("depends_on", [])
        if deps:
            dep_names = []
            for d in deps:
                for t in data["tasks"]:
                    if t["id"] == d:
                        dep_names.append(t["name"])
            if dep_names:
                lines.append(f"> - 依赖：{', '.join(dep_names)}")

    # 任务完成顺序表
    lines.append(f"\n## 任务完成顺序表\n")
    lines.append("| # | 任务名称 | 截止日期 | 状态 | 预计耗时 | 难度 | 依赖 | 实际耗时 |")
    lines.append("|---|----------|----------|------|----------|------|------|----------|")
    
    critical_ids = {t["id"] for t in critical.get("path", [])} if critical else set()
    
    for i, t in enumerate(analysis["ordered_tasks"], 1):
        urgency = t.get("urgency", "")
        icon = {"临期": "黄", "充裕": "绿", "逾期": "红"}.get(urgency, "")
        is_critical = " (关键路径)" if t["id"] in critical_ids else ""
        status_display = {
            "completed": "已完成",
            "pending": icon + " " + urgency + is_critical if urgency else "待完成",
        }.get(t.get("status", "pending"), t.get("status", "pending"))
        actual = f"{t['actual_hours']}h" if t.get("actual_hours") else "-"
        
        # 依赖显示
        deps = t.get("depends_on", [])
        dep_display = ""
        if deps:
            dep_names = []
            for d in deps:
                for tt in data["tasks"]:
                    if tt["id"] == d:
                        dep_names.append(tt["name"])
            dep_display = ", ".join(dep_names) if dep_names else ", ".join(deps)
        
        lines.append(
            f"| {i} | {t['name']} | {t['deadline']} | {status_display} "
            f"| {t['estimated_hours']}h | {t.get('difficulty', '中等')} | {dep_display or '-'} | {actual} |"
        )

    # 逾期任务
    if analysis["overdue_tasks"]:
        lines.append(f"\n## 逾期未完成任务\n")
        for t in analysis["overdue_tasks"]:
            days = (date.today() - datetime.strptime(t["deadline"], "%Y-%m-%d").date()).days
            lines.append(f"- **{t['name']}** — 截止 {t['deadline']}，已逾期 **{days} 天**")

    # 风险预警
    if analysis["impossible_tasks"]:
        lines.append(f"\n## 风险预警：按当前进度可能无法完成\n")
        for t in analysis["impossible_tasks"]:
            lines.append(f"- **{t['name']}** — {t.get('risk_detail', '')}")

    # 甘特图概览
    gantt = analysis.get("gantt_data", {})
    if gantt and gantt.get("tasks"):
        lines.append(f"\n## 甘特图概览\n")
        lines.append(f"> 项目区间: {gantt['start_date']} ~ {gantt['end_date']}\n")
        lines.append("| 任务 | 开始 | 结束 | 持续(天) | 关键路径 |")
        lines.append("|------|------|------|----------|----------|")
        for gt in gantt["tasks"]:
            is_cp = "是" if gt.get("is_critical") else ""
            lines.append(f"| {gt['name']} | {gt['start_date']} | {gt['end_date']} | {gt['duration_days']} | {is_cp} |")

    # 日程计划
    lines.append(f"\n## 未来7天日程计划\n")
    for day in analysis["schedule_plan"]:
        lines.append(f"### {day['date']} ({day['weekday']}) — {day['day_label']}")
        lines.append(f"> 可用时间: {day.get('available_hours', settings.get('daily_available_hours', 5))}h")
        
        # 显示固定时间段
        blocks = day.get("fixed_blocks", [])
        if blocks:
            block_strs = [f"{b.get('name', '')} ({b.get('hours', 0)}h)" for b in blocks]
            lines.append(f"> 固定占用: {', '.join(block_strs)}")
        
        if day["tasks"]:
            for t in day["tasks"]:
                lines.append(f"- {t['name']} ({t['estimated_hours']}h, {t.get('difficulty', '中等')})")
            lines.append(f"> 当日计划: {day['total_hours']}h / 空闲: {day['remaining_slots']}h\n")
        else:
            lines.append(f"> 暂无安排，空闲: {day['remaining_slots']}h\n")

    # AI 洞察
    if analysis.get("ai_insights"):
        lines.append(f"\n## AI 洞察建议\n")
        for insight in analysis["ai_insights"]:
            lines.append(f"- {insight}")

    return "\n".join(lines)


def _get_blocked_info(tasks: list[dict]) -> list[dict]:
    """获取被阻塞任务的信息"""
    completed_ids = {t["id"] for t in tasks if t.get("status") == "completed"}
    task_map = {t["id"]: t for t in tasks}
    
    blocked = []
    for t in tasks:
        if t.get("status") == "completed":
            continue
        deps = t.get("depends_on", [])
        unmet = [d for d in deps if d not in completed_ids]
        if unmet:
            unmet_names = [task_map[d]["name"] if d in task_map else d for d in unmet]
            blocked.append({"task": t, "unmet": unmet_names})
    
    return blocked


def generate_ics_calendar(analysis: dict, data: dict) -> str:
    """
    生成 iCalendar (.ics) 格式的日历文件内容。
    
    基于甘特图数据生成 VEVENT 条目，每个任务作为一个事件。
    包含固定时间段作为 BUSY 事件。
    
    返回 .ics 文件内容字符串。
    """
    now_utc = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Task Manager//WorkBuddy//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:AI任务管理器 - 任务日程",
        "X-WR-TIMEZONE:Asia/Shanghai",
        "BEGIN:VTIMEZONE",
        "TZID:Asia/Shanghai",
        "BEGIN:STANDARD",
        "TZOFFSETFROM:+0800",
        "TZOFFSETTO:+0800",
        "TZNAME:CST",
        "DTSTART:19700101T000000",
        "END:STANDARD",
        "END:VTIMEZONE",
    ]
    
    settings = data.get("settings", {})
    
    # 1. 任务作为全天事件
    for task in data["tasks"]:
        if task.get("status") == "completed":
            continue
        
        # 使用 deadline 作为事件日期
        deadline = task.get("deadline", "")
        if deadline:
            dt = deadline.replace("-", "")
            uid = f"task-{task['id']}@ai-task-manager"
            name = task["name"].replace(",", "\\,").replace(";", "\\;")
            desc_parts = [
                f"预计耗时: {task.get('estimated_hours', '-')}h",
                f"难度: {task.get('difficulty', '中等')}",
            ]
            deps = task.get("depends_on", [])
            if deps:
                dep_names = []
                for d in deps:
                    for tt in data["tasks"]:
                        if tt["id"] == d:
                            dep_names.append(tt["name"])
                if dep_names:
                    desc_parts.append(f"依赖: {', '.join(dep_names)}")
            
            description = "\\n".join(desc_parts)
            
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTART;VALUE=DATE:{dt}",
                f"DTEND;VALUE=DATE:{dt}",
                f"SUMMARY:{name} [AI任务]",
                f"DESCRIPTION:{description}",
                "CATEGORIES:任务",
                "END:VEVENT",
            ])
    
    # 2. 固定时间段作为 BUSY 事件
    weekly = settings.get("weekly_schedule", {})
    if weekly:
        today = date.today()
        weekday_map = {"周一": 0, "周二": 1, "周三": 2, "周四": 3, "周五": 4, "周六": 5, "周日": 6}
        
        for wday_name, day_info in weekly.items():
            blocks = day_info.get("fixed_blocks", [])
            if not blocks:
                continue
            
            target_wday = weekday_map.get(wday_name, -1)
            if target_wday < 0:
                continue
            
            # 找到最近一次该星期几
            current_wday = today.weekday()
            days_ahead = target_wday - current_wday
            if days_ahead < 0:
                days_ahead += 7
            
            for block in blocks:
                block_date = today + timedelta(days=days_ahead)
                dt = block_date.strftime("%Y%m%d")
                start_time = block.get("start", "08:00")
                end_time = block.get("end", "12:00")
                name = block.get("name", "固定活动")
                
                start_dt = f"{dt}T{start_time.replace(':', '')}00"
                end_dt = f"{dt}T{end_time.replace(':', '')}00"
                
                uid = f"block-{wday_name}-{name}-{block_date.isoformat()}@ai-task-manager"
                
                # 生成 RRULE 重复（每周）
                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:{uid}",
                    f"DTSTART;TZID=Asia/Shanghai:{start_dt}",
                    f"DTEND;TZID=Asia/Shanghai:{end_dt}",
                    f"SUMMARY:{name} [固定时段]",
                    "TRANSP:OPAQUE",
                    "RRULE:FREQ=WEEKLY",
                    "CATEGORIES:固定时段",
                    "END:VEVENT",
                ])
    
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def save_reports(analysis: dict, data: dict, output_dir: str, template_path: str) -> dict:
    """
    生成并保存所有报告文件。
    
    v2: 新增 .ics 日历文件
    
    返回: {"html": path, "md": path, "excel": path, "ics": path}
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # HTML 报告
    html_content = generate_html_report(analysis, data, template_path)
    html_path = out / "task_report.html"
    html_path.write_text(html_content, encoding="utf-8")

    # Markdown 报告
    md_content = generate_markdown_report(analysis, data)
    md_path = out / "task_report.md"
    md_path.write_text(md_content, encoding="utf-8")

    # Excel (CSV)
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from task_parser import export_to_excel
    excel_path = out / "tasks_backup.csv"
    export_to_excel(str(excel_path), data)
    
    # .ics 日历
    ics_content = generate_ics_calendar(analysis, data)
    ics_path = out / "task_calendar.ics"
    ics_path.write_text(ics_content, encoding="utf-8")

    return {
        "html": str(html_path),
        "md": str(md_path),
        "excel": str(excel_path),
        "ics": str(ics_path),
    }
