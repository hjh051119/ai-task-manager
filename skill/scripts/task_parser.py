#!/usr/bin/env python3
"""
AI 任务管理器 — 任务解析器
负责数据校验、规范化、自由文本预提取（AI 完成主解析，本脚本做兜底和校验）

v2 更新：
- 支持任务依赖关系 (depends_on)
- 支持每周日历设置 (weekly_schedule)
- 支持固定时间段标记 (fixed_time_blocks)
"""

import re
import json
import uuid
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional


DIFFICULTY_MAP = {
    "简单": "简单", "easy": "简单", "容易": "简单", "简": "简单",
    "中等": "中等", "medium": "中等", "中": "中等", "一般": "中等",
    "困难": "困难", "hard": "困难", "难": "困难", "高难度": "困难",
}

DIFFICULTY_ORDER = {"简单": 1, "中等": 2, "困难": 3}

# 默认每周日程（小时）
DEFAULT_WEEKLY_SCHEDULE = {
    "周一": {"available_hours": 5.0, "fixed_blocks": []},
    "周二": {"available_hours": 5.0, "fixed_blocks": []},
    "周三": {"available_hours": 5.0, "fixed_blocks": []},
    "周四": {"available_hours": 5.0, "fixed_blocks": []},
    "周五": {"available_hours": 5.0, "fixed_blocks": []},
    "周六": {"available_hours": 8.0, "fixed_blocks": []},
    "周日": {"available_hours": 8.0, "fixed_blocks": []},
}

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def normalize_difficulty(raw: str) -> str:
    """将各种难度表达标准化为 简单/中等/困难"""
    raw_lower = raw.strip().lower()
    for key, value in DIFFICULTY_MAP.items():
        if key in raw_lower:
            return value
    return "中等"  # 默认中等


def parse_date(raw: str) -> Optional[str]:
    """尝试从自由文本中解析日期，返回 YYYY-MM-DD 格式"""
    raw = raw.strip()

    patterns = [
        (r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})[日号]?", lambda m: f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"),
        (r"(\d{1,2})月(\d{1,2})[日号]", lambda m: f"{datetime.now().year:04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"),
        (r"下周([一二三四五六日天])", lambda m: _next_weekday(m.group(1))),
        (r"本周([一二三四五六日天])", lambda m: _this_weekday(m.group(1))),
        (r"明天", lambda m: _days_from_now(1)),
        (r"后天", lambda m: _days_from_now(2)),
        (r"大后天", lambda m: _days_from_now(3)),
        (r"(\d+)天后", lambda m: _days_from_now(int(m.group(1)))),
        (r"今天", lambda m: date.today().isoformat()),
    ]

    for pattern, converter in patterns:
        match = re.search(pattern, raw)
        if match:
            return converter(match)

    return None


def _days_from_now(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def _this_weekday(chinese_day: str) -> str:
    day_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
    target = day_map.get(chinese_day, 0)
    today = date.today()
    current = today.weekday()
    delta = target - current
    return (today + timedelta(days=delta)).isoformat()


def _next_weekday(chinese_day: str) -> str:
    return (date.fromisoformat(_this_weekday(chinese_day)) + timedelta(days=7)).isoformat()


def extract_hours(raw: str) -> Optional[float]:
    """从文本中提取预计耗时（小时）"""
    patterns = [
        r"(\d+(?:\.\d+)?)\s*(?:小时|h|H|个钟|钟头)",
        r"(?:预计|大概|大约|约|需要|耗时|用时)\D*(\d+(?:\.\d+)?)\s*(?:小时|h|H)?",
        r"(\d+(?:\.\d+)?)\s*(?:分钟|min)",
    ]
    for pattern in patterns:
        match = re.search(pattern, raw)
        if match:
            val = float(match.group(1))
            if "分钟" in pattern or "min" in match.group(0).lower():
                val /= 60
            return val
    return None


def extract_name(raw: str) -> str:
    """从自由文本中提取任务名称"""
    # 去除时间、难度、依赖等修饰信息
    cleaned = re.sub(r"(下?周[一二三四五六日天]|今天|明天|后天|大后天|\d+天后)", "", raw)
    cleaned = re.sub(r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日号]?)", "", cleaned)
    cleaned = re.sub(r"(\d{1,2}月\d{1,2}[日号])", "", cleaned)
    cleaned = re.sub(r"(\d+(?:\.\d+)?\s*(?:小时|h|H|分钟|min))", "", cleaned)
    cleaned = re.sub(r"(简单|中等|困难|容易|一般|高难度|难)", "", cleaned)
    cleaned = re.sub(r"(预计|大概|大约|约|需要|耗时|用时|截止|ddl|DDL|deadline)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(依赖[:：]\s*\S+)", "", cleaned)
    cleaned = re.sub(r"[，,。；;：:\s]+", " ", cleaned).strip()
    return cleaned if cleaned else raw.strip()


def extract_depends_on(raw: str, all_tasks: list[dict] = None) -> list[str]:
    """从自由文本中提取依赖关系
    
    支持的格式:
    - "依赖: task_name" 或 "依赖: task_id"
    - "requires: task_name" 
    - "需要先完成: task_name"
    """
    depends = []
    patterns = [
        r"依赖[:：]\s*(\S+)",
        r"requires?[:：]\s*(\S+)",
        r"需要先完成[:：]\s*(\S+)",
        r"前置任务[:：]\s*(\S+)",
    ]
    
    for pattern in patterns:
        match = re.search(pattern, raw)
        if match:
            dep_ref = match.group(1).strip().rstrip(",，;；")
            # 尝试通过名称匹配到已有任务的 ID
            if all_tasks:
                for t in all_tasks:
                    if t["name"] == dep_ref or t["id"] == dep_ref:
                        if t["id"] not in depends:
                            depends.append(t["id"])
                        break
                else:
                    # 没找到匹配，直接存储引用（可能是引用ID）
                    if dep_ref not in depends:
                        depends.append(dep_ref)
            else:
                depends.append(dep_ref)
    
    return depends


def create_task(
    name: str, 
    deadline: str, 
    estimated_hours: float, 
    difficulty: str, 
    task_id: str = None,
    depends_on: list[str] = None,
) -> dict:
    """创建标准化的任务对象
    
    v2: 新增 depends_on 字段，支持任务依赖关系
    """
    if task_id is None:
        task_id = f"t{uuid.uuid4().hex[:8]}"
    return {
        "id": task_id,
        "name": name.strip(),
        "deadline": deadline,
        "estimated_hours": round(estimated_hours, 1),
        "difficulty": normalize_difficulty(difficulty),
        "status": "pending",
        "actual_hours": None,
        "created_at": date.today().isoformat(),
        "completed_at": None,
        "depends_on": depends_on or [],
    }


def load_tasks(filepath: str) -> dict:
    """加载 JSON 任务文件，不存在则返回空结构
    
    v2: 默认设置包含 weekly_schedule 和 fixed_time_blocks
    """
    path = Path(filepath)
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            # 兼容旧版数据：如果没有 weekly_schedule，补充默认值
            settings = data.setdefault("settings", {})
            settings.setdefault("daily_available_hours", 5.0)
            settings.setdefault("weekly_schedule", dict(DEFAULT_WEEKLY_SCHEDULE))
            # 为旧任务补充 depends_on 字段
            for task in data.get("tasks", []):
                task.setdefault("depends_on", [])
            return data
    
    return {
        "tasks": [],
        "settings": {
            "daily_available_hours": 5.0,
            "weekly_schedule": dict(DEFAULT_WEEKLY_SCHEDULE),
        },
    }


def save_tasks(filepath: str, data: dict):
    """保存任务数据到 JSON 文件"""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def validate_task(task: dict) -> list[str]:
    """校验任务字段，返回错误列表
    
    v2: 增加 depends_on 字段校验
    """
    errors = []
    if not task.get("name"):
        errors.append("任务名称为空")
    if not task.get("deadline"):
        errors.append("截止日期为空")
    else:
        try:
            datetime.strptime(task["deadline"], "%Y-%m-%d")
        except ValueError:
            errors.append(f"日期格式错误: {task['deadline']}，应为 YYYY-MM-DD")
    if not isinstance(task.get("estimated_hours"), (int, float)) or task["estimated_hours"] <= 0:
        errors.append(f"预计耗时不合法: {task.get('estimated_hours')}")
    if task.get("difficulty") not in ("简单", "中等", "困难"):
        errors.append(f"难度不合法: {task.get('difficulty')}，应为 简单/中等/困难")
    if task.get("depends_on") is not None and not isinstance(task["depends_on"], list):
        errors.append(f"depends_on 应为列表: {task.get('depends_on')}")
    return errors


def validate_dependencies(tasks: list[dict]) -> list[str]:
    """验证任务依赖关系的合法性（无循环依赖、无自依赖、引用存在）
    
    返回警告信息列表，空列表表示依赖关系有效
    """
    warnings = []
    task_ids = {t["id"] for t in tasks}
    
    for task in tasks:
        deps = task.get("depends_on", [])
        for dep_id in deps:
            if dep_id == task["id"]:
                warnings.append(f"任务「{task['name']}」依赖自身，已忽略")
            elif dep_id not in task_ids:
                warnings.append(f"任务「{task['name']}」依赖不存在的任务 ID: {dep_id}")
    
    # 循环依赖检测 (DFS)
    def has_cycle():
        id_to_deps = {t["id"]: t.get("depends_on", []) for t in tasks}
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {tid: WHITE for tid in task_ids}
        
        def dfs(node):
            color[node] = GRAY
            for dep in id_to_deps.get(node, []):
                if dep not in color:
                    continue
                if color[dep] == GRAY:
                    return True
                if color[dep] == WHITE and dfs(dep):
                    return True
            color[node] = BLACK
            return False
        
        for tid in task_ids:
            if color[tid] == WHITE and dfs(tid):
                return True
        return False
    
    if has_cycle():
        warnings.append("⚠️ 检测到任务间的循环依赖，部分依赖关系将被忽略")
    
    return warnings


def export_to_excel(filepath: str, data: dict):
    """导出任务数据为 CSV（Excel 可打开）
    
    v2: 增加依赖列
    """
    import csv
    path = Path(filepath)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "任务名称", "截止日期", "预计耗时(小时)", "难度", "状态",
            "实际耗时(小时)", "创建日期", "完成日期", "依赖任务",
        ])
        for t in data["tasks"]:
            deps = ";".join(t.get("depends_on", []))
            writer.writerow([
                t["name"], t["deadline"], t["estimated_hours"], t["difficulty"],
                t["status"], t.get("actual_hours", ""), t.get("created_at", ""),
                t.get("completed_at", ""), deps,
            ])
    return str(path)


def get_day_available_hours(settings: dict, day_date: date) -> float:
    """根据周几和设置，返回某天的可用小时数
    
    v2: 优先使用 weekly_schedule，降级使用 daily_available_hours
    """
    weekday_cn = WEEKDAY_CN[day_date.weekday()]
    weekly = settings.get("weekly_schedule", {})
    
    if weekly and weekday_cn in weekly:
        return weekly[weekday_cn].get("available_hours", settings.get("daily_available_hours", 5.0))
    
    return settings.get("daily_available_hours", 5.0)


def get_day_fixed_blocks(settings: dict, day_date: date) -> list[dict]:
    """获取某天的固定时间段（如课程、会议等不可用时间）
    
    v2: 返回该日期的固定时间段列表
    """
    weekday_cn = WEEKDAY_CN[day_date.weekday()]
    weekly = settings.get("weekly_schedule", {})
    
    if weekly and weekday_cn in weekly:
        return weekly[weekday_cn].get("fixed_blocks", [])
    
    return []
