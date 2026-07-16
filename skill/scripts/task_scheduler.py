#!/usr/bin/env python3
"""
AI 任务管理器 — 调度引擎 v2
新增功能：
- 拓扑排序（Kahn 算法）处理任务依赖关系
- 依赖感知的完成顺序生成
- 关键路径分析（最长路径算法）
- 甘特图数据生成
- 日历感知调度（每周每天不同可用时间）
- 固定时间段排除
"""

from datetime import datetime, date, timedelta
from typing import Optional
from collections import deque


DIFFICULTY_ORDER = {"困难": 3, "中等": 2, "简单": 1}

# 状态标签
URGENT_DAYS = 2
URGENT_LABEL = "临期"
SAFE_LABEL = "充裕"
OVERDUE_LABEL = "逾期"

# 星期映射
WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def get_urgency_status(deadline_str: str) -> str:
    """根据截止日期返回紧急状态"""
    try:
        dl = datetime.strptime(deadline_str, "%Y-%m-%d").date()
    except ValueError:
        return SAFE_LABEL
    today = date.today()
    delta = (dl - today).days
    if delta < 0:
        return OVERDUE_LABEL
    elif delta <= URGENT_DAYS:
        return URGENT_LABEL
    else:
        return SAFE_LABEL


def get_days_until_deadline(deadline_str: str) -> int:
    """距离截止日期还剩多少天"""
    try:
        dl = datetime.strptime(deadline_str, "%Y-%m-%d").date()
        return (dl - date.today()).days
    except ValueError:
        return 999


# ============================================================
#  拓扑排序：Kahn 算法
# ============================================================

def topological_sort(tasks: list[dict]) -> list[dict]:
    """
    对任务进行拓扑排序，确保前置任务排在依赖它的任务之前。
    使用 Kahn 算法（BFS 入度法）。
    
    未完成的任务如果有已完成的前置任务，则视为依赖已满足。
    
    返回拓扑排序后的任务列表。
    如果存在循环依赖，仍会返回部分排序结果（循环内的任务随机排列）。
    """
    # 构建任务查找表
    task_map = {t["id"]: t for t in tasks}
    completed_ids = {t["id"] for t in tasks if t.get("status") == "completed"}
    
    # 计算入度（未满足的依赖数）
    in_degree = {}
    dependents = {}  # who depends on me (反向边)
    
    for t in tasks:
        tid = t["id"]
        in_degree[tid] = 0
        dependents[tid] = []
    
    for t in tasks:
        tid = t["id"]
        for dep_id in t.get("depends_on", []):
            if dep_id not in task_map:
                continue  # 引用不存在的任务，忽略
            if dep_id in completed_ids:
                continue  # 已完成的前置任务，忽略
            in_degree[tid] += 1
            if dep_id not in dependents:
                dependents[dep_id] = []
            dependents[dep_id].append(tid)
    
    # BFS
    queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
    sorted_order = []
    
    while queue:
        tid = queue.popleft()
        sorted_order.append(task_map[tid])
        for dependent in dependents.get(tid, []):
            in_degree[dependent] -= 1
            if in_degree[dependent] == 0:
                queue.append(dependent)
    
    # 如果有环，剩余任务按原始顺序追加
    sorted_ids = {t["id"] for t in sorted_order}
    remaining = [t for t in tasks if t["id"] not in sorted_ids]
    sorted_order.extend(remaining)
    
    return sorted_order


def _compute_earliest_start(
    task: dict,
    task_map: dict,
    earliest_start: dict,
    daily_hours_map: dict,
    today: date,
) -> float:
    """
    递归计算任务的最早开始"累积小时数"（从今天起算）。
    如果任务有未完成的前置依赖，最早开始时间 = max(所有前置任务的最早完成时间)。
    
    daily_hours_map: {date_str: available_hours}
    """
    tid = task["id"]
    if tid in earliest_start:
        return earliest_start[tid]
    
    # 前置任务的最早完成时间
    max_predecessor_finish = 0.0
    for dep_id in task.get("depends_on", []):
        if dep_id not in task_map:
            continue
        dep_task = task_map[dep_id]
        if dep_task.get("status") == "completed":
            continue
        dep_finish = _compute_earliest_start(dep_task, task_map, earliest_start, daily_hours_map, today)
        dep_finish += dep_task.get("estimated_hours", 0)
        max_predecessor_finish = max(max_predecessor_finish, dep_finish)
    
    earliest_start[tid] = max_predecessor_finish
    return earliest_start[tid]


# ============================================================
#  关键路径分析
# ============================================================

def find_critical_path(tasks: list[dict], daily_hours: float = 5.0) -> dict:
    """
    找出项目中的关键路径——最长的任务依赖链。
    关键路径上的任务如果延期，会导致整个项目延期。
    
    使用 DAG 最长路径算法（取反边权后求最短路径，或者直接 DP）。
    
    返回:
    {
        "path": [...],          # 关键路径上的任务列表
        "total_hours": float,   # 关键路径总耗时
        "all_paths": [...],     # 所有依赖链（用于甘特图着色）
    }
    """
    pending = [t for t in tasks if t.get("status") != "completed"]
    if not pending:
        return {"path": [], "total_hours": 0, "all_paths": []}
    
    task_map = {t["id"]: t for t in tasks}
    
    # 找到所有"终点"任务（不被任何未完成任务依赖的任务）
    all_dep_ids = set()
    for t in pending:
        for dep_id in t.get("depends_on", []):
            if dep_id in task_map and task_map[dep_id].get("status") != "completed":
                all_dep_ids.add(dep_id)
    
    end_tasks = [t for t in pending if t["id"] not in all_dep_ids]
    if not end_tasks:
        end_tasks = pending  # 全部都是被依赖的（可能是环）
    
    # 找到所有"起点"任务（不依赖任何未完成任务的任务）
    start_tasks = [
        t for t in pending
        if not any(
            dep_id in task_map and task_map[dep_id].get("status") != "completed"
            for dep_id in t.get("depends_on", [])
        )
    ]
    if not start_tasks:
        start_tasks = pending
    
    # DP 计算每个任务到终点的最长路径
    # 拓扑排序后 DP
    sorted_tasks = topological_sort(pending)
    
    # 前向 DP: 计算从起点到每个任务的最长距离
    longest_to = {}
    prev_task = {}
    
    for t in sorted_tasks:
        tid = t["id"]
        hours = t.get("estimated_hours", 0)
        # 检查所有前置
        deps = [d for d in t.get("depends_on", []) if d in task_map and task_map[d].get("status") != "completed"]
        if not deps:
            longest_to[tid] = hours
            prev_task[tid] = None
        else:
            best_dep = None
            best_val = 0
            for dep in deps:
                if dep in longest_to and longest_to[dep] > best_val:
                    best_val = longest_to[dep]
                    best_dep = dep
            longest_to[tid] = best_val + hours
            prev_task[tid] = best_dep
    
    # 找到最长路径的终点
    if not longest_to:
        return {"path": [], "total_hours": 0, "all_paths": []}
    
    max_end = max(end_tasks, key=lambda t: longest_to.get(t["id"], 0))
    total_hours = longest_to.get(max_end["id"], 0)
    
    # 回溯构建路径
    path = []
    current_id = max_end["id"]
    while current_id:
        path.append(task_map[current_id])
        current_id = prev_task.get(current_id)
    path.reverse()
    
    return {
        "path": path,
        "total_hours": round(total_hours, 1),
        "all_paths": [],  # 如有需要可扩展
    }


# ============================================================
#  排序算法（考虑依赖关系）
# ============================================================

def sort_tasks(tasks: list[dict]) -> list[dict]:
    """
    对任务进行排序，返回排序后的任务列表（原列表不变）。
    
    v2 排序规则：
    1. 拓扑排序确保依赖顺序
    2. 在拓扑等价的层级内按以下优先级：
       a. 逾期任务置顶
       b. 截止日期升序
       c. 困难优先
       d. 耗时短优先
    """
    if not tasks:
        return []
    
    # 分离已完成和未完成
    completed = [t for t in tasks if t.get("status") == "completed"]
    pending = [t for t in tasks if t.get("status") != "completed"]
    
    if not pending:
        return completed
    
    # 拓扑排序
    topo_sorted = topological_sort(pending)
    
    # 对每个"层级"（依赖深度相同）内的任务进行次级排序
    # 计算每个任务的依赖深度
    task_map = {t["id"]: t for t in tasks}
    
    def get_depth(tid, visited=None):
        if visited is None:
            visited = set()
        if tid in visited:
            return 0
        visited.add(tid)
        t = task_map.get(tid)
        if not t:
            return 0
        deps = [
            d for d in t.get("depends_on", [])
            if d in task_map and task_map[d].get("status") != "completed"
        ]
        if not deps:
            return 0
        return 1 + max(get_depth(d, visited.copy()) for d in deps)
    
    # 按层级分组
    depths = {}
    for t in topo_sorted:
        depths[t["id"]] = get_depth(t["id"])
    
    # 分层排序
    result = []
    # 先按 depth 分组，组内按次级规则排序
    by_depth = {}
    for t in topo_sorted:
        d = depths.get(t["id"], 0)
        by_depth.setdefault(d, []).append(t)
    
    for d in sorted(by_depth.keys()):
        group = by_depth[d]
        group_sorted = sorted(group, key=lambda t: (
            0 if get_urgency_status(t["deadline"]) == OVERDUE_LABEL else 1,
            get_days_until_deadline(t["deadline"]),
            -DIFFICULTY_ORDER.get(t.get("difficulty", "中等"), 2),
            t.get("estimated_hours", 999),
        ))
        result.extend(group_sorted)
    
    return completed + result


# ============================================================
#  不可能任务检测（考虑依赖关系和每日不同可用时间）
# ============================================================

def detect_impossible_tasks(
    tasks: list[dict],
    daily_hours: float = 5.0,
    today: Optional[date] = None,
    settings: Optional[dict] = None,
) -> list[dict]:
    """
    检测按当前进度不可能完成的任务。
    
    v2 改进：
    - 考虑任务依赖关系（前置任务必须先完成）
    - 考虑每周每天不同的可用时间
    - 考虑固定时间段占用
    
    返回带 risk 标记的任务列表（不修改原列表）。
    """
    if today is None:
        today = date.today()

    pending = [t for t in tasks if t.get("status") != "completed"]
    sorted_pending = sort_tasks(pending)  # 使用 v2 排序
    
    task_map = {t["id"]: t for t in tasks}

    def get_hours_for_day(day: date) -> float:
        """获取某天的可用小时数，考虑 weekly_schedule"""
        if settings is None:
            return daily_hours
        weekday_cn = WEEKDAY_CN[day.weekday()]
        weekly = settings.get("weekly_schedule", {})
        if weekly and weekday_cn in weekly:
            day_info = weekly[weekday_cn]
            avail = day_info.get("available_hours", daily_hours)
            # 减去固定时间块
            blocks = day_info.get("fixed_blocks", [])
            blocked = sum(b.get("hours", 0) for b in blocks)
            return max(0, avail - blocked)
        return daily_hours

    result = []
    # 模拟时间线
    current_day = today
    remaining_today = get_hours_for_day(today)
    cumulative_days = 0  # 从今天起经过的天数

    for task in sorted_pending:
        days_left = get_days_until_deadline(task["deadline"])
        if days_left < 0:
            task_copy = {**task, "risk": "overdue", "risk_detail": "已逾期"}
            result.append(task_copy)
            continue
        
        # 计算：要完成此任务需要消耗多少"日历天"
        # 考虑前置依赖：需要等前置任务完成
        hours_needed = task.get("estimated_hours", 0)
        
        # 模拟消耗时间
        simulated_day = current_day
        sim_remaining = remaining_today
        days_consumed = 0
        
        hours_left = hours_needed
        while hours_left > 0:
            if hours_left <= sim_remaining:
                sim_remaining -= hours_left
                hours_left = 0
            else:
                hours_left -= sim_remaining
                days_consumed += 1
                simulated_day = today + timedelta(days=cumulative_days + days_consumed)
                sim_remaining = get_hours_for_day(simulated_day)
        
        # 累计使用
        remaining_today = sim_remaining
        cumulative_days += days_consumed
        current_day = today + timedelta(days=cumulative_days)
        
        # 完成此任务的日期
        finish_day_offset = cumulative_days
        if remaining_today < get_hours_for_day(current_day):
            # 当天已经开始消耗
            pass
        
        # 判断是否能在截止日期前完成
        total_available_before_deadline = 0.0
        for d in range(days_left + 1):
            day = today + timedelta(days=d)
            total_available_before_deadline += get_hours_for_day(day)
        
        # 计算在此任务之前需要完成的任务的累积时间
        preceding_hours = 0.0
        seen_task = False
        for t in sorted_pending:
            if t["id"] == task["id"]:
                seen_task = True
            if not seen_task:
                preceding_hours += t.get("estimated_hours", 0)
        
        needed_total = preceding_hours + task.get("estimated_hours", 0)
        
        if needed_total > total_available_before_deadline:
            task_copy = {
                **task,
                "risk": "impossible",
                "risk_detail": (
                    f"按当前进度，截止({task['deadline']})前仅剩 "
                    f"{total_available_before_deadline:.1f}h 可用时间，"
                    f"需要 {needed_total:.1f}h（含前置任务）"
                ),
            }
        else:
            task_copy = {**task, "risk": "ok", "risk_detail": ""}

        result.append(task_copy)

    return result


# ============================================================
#  甘特图数据生成
# ============================================================

def generate_gantt_data(
    tasks: list[dict],
    daily_hours: float = 5.0,
    today: Optional[date] = None,
    settings: Optional[dict] = None,
) -> dict:
    """
    生成甘特图所需的结构化数据。
    
    返回:
    {
        "tasks": [
            {
                "id": str,
                "name": str,
                "start_date": "YYYY-MM-DD",
                "end_date": "YYYY-MM-DD",
                "start_offset": float,  # 从起点开始的偏移(天)
                "duration_days": float,
                "color": str,
                "depends_on": [...],
                "is_critical": bool,
                "status": str,
            },
            ...
        ],
        "total_days": int,
        "start_date": "YYYY-MM-DD",
        "end_date": "YYYY-MM-DD",
    }
    """
    if today is None:
        today = date.today()

    pending = [t for t in tasks if t.get("status") != "completed"]
    if not pending:
        return {"tasks": [], "total_days": 7, "start_date": today.isoformat(), "end_date": (today + timedelta(days=7)).isoformat()}

    def get_hours_for_day(day: date) -> float:
        if settings is None:
            return daily_hours
        weekday_cn = WEEKDAY_CN[day.weekday()]
        weekly = settings.get("weekly_schedule", {})
        if weekly and weekday_cn in weekly:
            day_info = weekly[weekday_cn]
            avail = day_info.get("available_hours", daily_hours)
            blocks = day_info.get("fixed_blocks", [])
            blocked = sum(b.get("hours", 0) for b in blocks)
            return max(0, avail - blocked)
        return daily_hours

    # 使用拓扑排序确保依赖顺序
    sorted_pending = topological_sort(pending)
    
    # 关键路径
    critical = find_critical_path(tasks, daily_hours)
    critical_ids = {t["id"] for t in critical.get("path", [])}
    
    # 模拟调度：分配每个任务的开始和结束日期
    current_day = today
    remaining_today = get_hours_for_day(today)
    
    gantt_tasks = []
    
    for task in sorted_pending:
        hours_needed = task.get("estimated_hours", 0)
        start_day = current_day
        
        # 消耗时间
        sim_day = current_day
        sim_remaining = remaining_today
        days_elapsed = 0
        hours_left = hours_needed
        
        while hours_left > 0:
            if hours_left <= sim_remaining:
                sim_remaining -= hours_left
                hours_left = 0
            else:
                hours_left -= sim_remaining
                days_elapsed += 1
                sim_day = today + timedelta(days=(current_day - today).days + days_elapsed)
                sim_remaining = get_hours_for_day(sim_day)
        
        end_day = sim_day
        
        # 更新状态
        remaining_today = sim_remaining
        current_day = sim_day
        
        # 确定颜色
        urgency = get_urgency_status(task["deadline"])
        if urgency == OVERDUE_LABEL:
            color = "#ef4444"  # 红色
        elif urgency == URGENT_LABEL:
            color = "#f59e0b"  # 黄色
        elif task["id"] in critical_ids:
            color = "#ef4444"  # 关键路径红色
        else:
            color = "#3b82f6"  # 蓝色
        
        # 确定实际依赖（排除已完成的前置任务）
        task_map = {t["id"]: t for t in tasks}
        real_deps = [
            d for d in task.get("depends_on", [])
            if d in task_map and task_map[d].get("status") != "completed"
        ]
        
        gantt_tasks.append({
            "id": task["id"],
            "name": task["name"],
            "start_date": start_day.isoformat(),
            "end_date": end_day.isoformat(),
            "start_offset": (start_day - today).days,
            "duration_days": round((end_day - start_day).days + 0.5, 1),  # 至少0.5天
            "color": color,
            "depends_on": real_deps,
            "is_critical": task["id"] in critical_ids,
            "status": task.get("status", "pending"),
            "urgency": urgency,
            "estimated_hours": task.get("estimated_hours", 0),
            "difficulty": task.get("difficulty", "中等"),
        })
    
    # 总体时间范围
    if gantt_tasks:
        max_offset = max(t["start_offset"] + t["duration_days"] for t in gantt_tasks)
        total_days = max(int(max_offset) + 2, 7)
        end_date = today + timedelta(days=total_days)
    else:
        total_days = 7
        end_date = today + timedelta(days=7)
    
    return {
        "tasks": gantt_tasks,
        "total_days": total_days,
        "start_date": today.isoformat(),
        "end_date": end_date.isoformat(),
    }


# ============================================================
#  日历感知的 7 天计划
# ============================================================

def _generate_7day_plan(
    ordered_tasks: list[dict],
    daily_hours: float,
    settings: Optional[dict] = None,
) -> list[dict]:
    """
    生成未来7天的日程计划。
    
    v2: 支持每周每天不同的可用时间
    """
    today = date.today()
    plan = []

    def get_hours_for_day(day: date) -> float:
        if settings is None:
            return daily_hours
        weekday_cn = WEEKDAY_CN[day.weekday()]
        weekly = settings.get("weekly_schedule", {})
        if weekly and weekday_cn in weekly:
            day_info = weekly[weekday_cn]
            avail = day_info.get("available_hours", daily_hours)
            blocks = day_info.get("fixed_blocks", [])
            blocked = sum(b.get("hours", 0) for b in blocks)
            return max(0, avail - blocked)
        return daily_hours
    
    def get_day_blocks(day: date) -> list[dict]:
        if settings is None:
            return []
        weekday_cn = WEEKDAY_CN[day.weekday()]
        weekly = settings.get("weekly_schedule", {})
        if weekly and weekday_cn in weekly:
            return weekly[weekday_cn].get("fixed_blocks", [])
        return []

    pending_tasks = [t for t in ordered_tasks if t.get("status") != "completed"]
    task_index = 0

    for day_offset in range(7):
        current_day = today + timedelta(days=day_offset)
        day_tasks = []
        remaining_hours = get_hours_for_day(current_day)

        while task_index < len(pending_tasks) and remaining_hours > 0:
            task = pending_tasks[task_index]
            dl = get_days_until_deadline(task["deadline"])
            if dl < day_offset:
                task_index += 1
                continue
            if task["estimated_hours"] <= remaining_hours:
                day_tasks.append(task)
                remaining_hours -= task["estimated_hours"]
                task_index += 1
            else:
                break

        fixed_blocks = get_day_blocks(current_day)
        
        plan.append({
            "date": current_day.isoformat(),
            "weekday": WEEKDAY_CN[current_day.weekday()],
            "day_label": "今天" if day_offset == 0 else ("明天" if day_offset == 1 else f"{day_offset}天后"),
            "tasks": day_tasks,
            "total_hours": round(sum(t["estimated_hours"] for t in day_tasks), 1),
            "remaining_slots": round(remaining_hours, 1),
            "available_hours": get_hours_for_day(current_day),
            "fixed_blocks": fixed_blocks,
        })

    return plan


# ============================================================
#  主入口：生成完整分析
# ============================================================

def generate_completion_order(
    tasks: list[dict],
    daily_hours: float = 5.0,
    settings: Optional[dict] = None,
) -> dict:
    """
    生成完整的任务完成顺序表和分析结果。
    
    v2 增强：
    - 拓扑排序考虑依赖关系
    - 关键路径分析
    - 甘特图数据
    - 日历感知调度
    
    返回:
    {
        "ordered_tasks": [...],
        "today_recommendation": {...},
        "impossible_tasks": [...],
        "overdue_tasks": [...],
        "stats": {...},
        "schedule_plan": [...],
        "gantt_data": {...},
        "critical_path": {...},
        "ai_insights": [],
    }
    """
    # v2 排序（拓扑 + 优先级）
    ordered = sort_tasks(tasks)

    # 添加状态标签
    for t in ordered:
        t["urgency"] = get_urgency_status(t["deadline"])

    # 检测不可能任务（考虑日历）
    risk_analysis = detect_impossible_tasks(ordered, daily_hours, settings=settings)

    # 今日推荐：第一个 pending + 未逾期 + 依赖已满足的任务
    today_recommendation = None
    completed_ids = {t["id"] for t in tasks if t.get("status") == "completed"}
    
    for t in ordered:
        status = t.get("status", "pending")
        urgency = get_urgency_status(t["deadline"])
        if status != "completed" and urgency != OVERDUE_LABEL:
            # 检查依赖是否已满足
            deps_met = all(
                dep in completed_ids
                for dep in t.get("depends_on", [])
            )
            if deps_met:
                today_recommendation = t
                break
    
    if today_recommendation is None and ordered:
        for t in ordered:
            if t.get("status") != "completed":
                deps_met = all(
                    dep in completed_ids
                    for dep in t.get("depends_on", [])
                )
                if deps_met:
                    today_recommendation = t
                    break

    # 分类
    impossible = [r for r in risk_analysis if r.get("risk") == "impossible"]
    overdue_tasks = [r for r in risk_analysis if r.get("risk") == "overdue"]

    # 统计
    total = len(tasks)
    completed = sum(1 for t in tasks if t.get("status") == "completed")
    pending = total - completed
    n_overdue = len(overdue_tasks)
    n_urgent = sum(1 for t in ordered if t.get("status") != "completed" and get_urgency_status(t["deadline"]) == URGENT_LABEL)
    n_safe = pending - n_overdue - n_urgent
    n_impossible = len(impossible)
    total_est = sum(t.get("estimated_hours", 0) for t in tasks)
    total_act = sum(t.get("actual_hours") or 0 for t in tasks if t.get("status") == "completed")

    stats = {
        "total": total,
        "completed": completed,
        "pending": pending,
        "overdue": n_overdue,
        "urgent": n_urgent,
        "safe": n_safe,
        "impossible": n_impossible,
        "total_estimated_hours": round(total_est, 1),
        "total_actual_hours": round(total_act, 1),
        "completion_rate": round(completed / total * 100, 1) if total > 0 else 0,
    }

    # 最近7天日程计划（日历感知）
    schedule_plan = _generate_7day_plan(ordered, daily_hours, settings)

    # 关键路径
    critical_path = find_critical_path(tasks, daily_hours)

    # 甘特图数据
    gantt_data = generate_gantt_data(tasks, daily_hours, settings=settings)

    return {
        "ordered_tasks": ordered,
        "today_recommendation": today_recommendation,
        "impossible_tasks": impossible,
        "overdue_tasks": overdue_tasks,
        "stats": stats,
        "schedule_plan": schedule_plan,
        "gantt_data": gantt_data,
        "critical_path": critical_path,
        "ai_insights": [],  # 由 AI 填充
    }


# ============================================================
#  任务操作
# ============================================================

def mark_task_completed(data: dict, task_id: str, actual_hours: float) -> dict:
    """标记任务完成并反馈实际耗时"""
    for task in data["tasks"]:
        if task["id"] == task_id:
            task["status"] = "completed"
            task["actual_hours"] = actual_hours
            task["completed_at"] = date.today().isoformat()
            break
    return data


def get_efficiency_ratio(data: dict) -> float:
    """计算效率比：预计耗时 / 实际耗时 的平均值，>1 表示高估，<1 表示低估"""
    completed = [t for t in data["tasks"] if t.get("status") == "completed" and t.get("actual_hours")]
    if not completed:
        return 1.0
    ratios = [t["estimated_hours"] / t["actual_hours"] for t in completed]
    return round(sum(ratios) / len(ratios), 2)


def get_blocked_tasks(tasks: list[dict]) -> list[dict]:
    """
    找出所有被阻塞的任务（依赖未满足）。
    
    返回被阻塞的任务列表，每个任务附带缺失的前置任务信息。
    """
    completed_ids = {t["id"] for t in tasks if t.get("status") == "completed"}
    task_map = {t["id"]: t for t in tasks}
    
    blocked = []
    for t in tasks:
        if t.get("status") == "completed":
            continue
        deps = t.get("depends_on", [])
        unmet = [d for d in deps if d not in completed_ids]
        if unmet:
            blocked.append({
                "task": t,
                "unmet_dependencies": [
                    task_map[d]["name"] if d in task_map else d
                    for d in unmet
                ],
            })
    
    return blocked
