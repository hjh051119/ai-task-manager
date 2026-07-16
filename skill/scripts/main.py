#!/usr/bin/env python3
"""
AI 任务管理器 — 主入口
WorkBuddy 通过此脚本编排全流程：
  1. 加载数据 → 2. 调度分析 → 3. 生成报告 → 4. 保存结果

用法:
  python main.py --input data.txt                    # 从 txt 解析新任务
  python main.py --json tasks.json                    # 从 JSON 加载现有任务
  python main.py --json tasks.json --complete t001,3.5  # 标记任务完成
  python main.py --json tasks.json --add "数学作业,2026-07-20,5,困难"  # 添加任务
"""

import sys
import json
import argparse
from pathlib import Path

# 添加脚本目录到 path
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from task_parser import load_tasks, save_tasks, create_task, validate_task
from task_scheduler import generate_completion_order, mark_task_completed
from report_generator import save_reports


def get_default_json_path() -> str:
    """默认的 JSON 数据文件路径"""
    return str(Path(__file__).parent.parent / "tasks.json")


def get_template_path() -> str:
    """HTML 模板路径"""
    return str(Path(__file__).parent.parent / "assets" / "report_template.html")


def get_output_dir() -> str:
    """输出目录"""
    return str(Path(__file__).parent.parent)


def main():
    parser = argparse.ArgumentParser(description="AI 任务管理器")
    parser.add_argument("--json", type=str, help="任务 JSON 文件路径")
    parser.add_argument("--input", type=str, help="任务输入 txt 文件路径")
    parser.add_argument("--complete", type=str, help="标记任务完成，格式: task_id,actual_hours")
    parser.add_argument("--add", type=str, help="添加任务，格式: name,deadline,hours,difficulty")
    parser.add_argument("--daily-hours", type=float, default=5.0, help="每日可用小时数 (默认5)")
    parser.add_argument("--output", type=str, help="输出目录")
    parser.add_argument("--tasks-only", action="store_true", help="只输出任务 JSON，不生成报告")

    args = parser.parse_args()

    json_path = args.json or get_default_json_path()
    output_dir = args.output or get_output_dir()
    template_path = get_template_path()

    # 加载数据
    data = load_tasks(json_path)

    # 处理 --add
    if args.add:
        parts = args.add.split(",")
        if len(parts) >= 4:
            name, deadline, hours, difficulty = parts[0], parts[1], parts[2], parts[3]
            task = create_task(name.strip(), deadline.strip(), float(hours), difficulty.strip())
            errors = validate_task(task)
            if errors:
                print(f"❌ 任务数据错误: {', '.join(errors)}")
                sys.exit(1)
            data["tasks"].append(task)
            print(f"✅ 已添加任务: {task['name']}")
        else:
            print("❌ --add 格式错误，应为: name,deadline,hours,difficulty")
            sys.exit(1)

    # 处理 --complete
    if args.complete:
        parts = args.complete.split(",")
        if len(parts) >= 2:
            task_id, actual_hours = parts[0], parts[1]
            data = mark_task_completed(data, task_id.strip(), float(actual_hours))
            print(f"✅ 已标记任务完成: {task_id}, 实际耗时: {actual_hours}h")
        else:
            print("❌ --complete 格式错误，应为: task_id,actual_hours")
            sys.exit(1)

    # 更新设置
    data.setdefault("settings", {})["daily_available_hours"] = args.daily_hours

    # 保存数据
    save_tasks(json_path, data)

    # 调度分析（v2: 传入 settings 支持日历感知）
    analysis = generate_completion_order(
        data["tasks"],
        args.daily_hours,
        settings=data.get("settings", {}),
    )

    if args.tasks_only:
        print(json.dumps({"tasks": data["tasks"], "analysis": analysis}, ensure_ascii=False, indent=2))
        return

    # 生成报告
    reports = save_reports(analysis, data, output_dir, template_path)

    print(f"\n✅ 报告已生成:")
    print(f"   HTML 看板: {reports['html']}")
    print(f"   Markdown:  {reports['md']}")
    print(f"   Excel备份: {reports['excel']}")
    print(f"   JSON数据:  {json_path}")

    # 输出摘要
    stats = analysis["stats"]
    print(f"\n📊 任务总览: {stats['total']}个任务")
    print(f"   ✅ 已完成: {stats['completed']}  |  ⏳ 待完成: {stats['pending']}")
    print(f"   ⚠️ 逾期: {stats['overdue']}  |   临期: {stats['urgent']}  |   充裕: {stats['safe']}")
    if stats["impossible"] > 0:
        print(f"   🔴 不可能完成: {stats['impossible']}")

    if analysis["today_recommendation"]:
        rec = analysis["today_recommendation"]
        print(f"\n🎯 今日推荐: {rec['name']} (截止{rec['deadline']}, {rec['estimated_hours']}h, {rec.get('difficulty', '中等')})")


if __name__ == "__main__":
    main()
