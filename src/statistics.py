"""
统计分析模块
按科室/检验项目/时段/星期聚合危急值链路数据
计算确认率、平均响应时长、超时率，生成同比环比数据
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

from .models import (
    ChainLink,
    ChainStatus,
    SeverityLevel,
)


# 时段枚举（与 breakpoint_detector 保持一致）
class TimePeriod(Enum):
    """时段枚举"""
    MORNING = "MORNING"       # 上午 (8:00-12:00)
    AFTERNOON = "AFTERNOON"   # 下午 (12:00-18:00)
    NIGHT = "NIGHT"           # 夜班 (18:00-次日8:00)
    HOLIDAY = "HOLIDAY"       # 假日


@dataclass
class DeptStatistics:
    """
    科室维度统计结果
    """
    dept: str
    dept_code: str
    total_count: int = 0
    confirmed_count: int = 0
    broken_count: int = 0
    confirmation_rate: float = 0.0
    avg_response_time: Optional[float] = None  # 分钟
    avg_time_to_notify: Optional[float] = None
    avg_time_to_acknowledge: Optional[float] = None
    avg_time_to_handle: Optional[float] = None
    timeout_count: int = 0
    timeout_rate: float = 0.0

    # 时段分布
    morning_count: int = 0
    afternoon_count: int = 0
    night_count: int = 0
    holiday_count: int = 0

    # 严重等级分布
    normal_count: int = 0
    warning_count: int = 0
    serious_count: int = 0
    critical_count: int = 0

    # 按检验项目统计（检验项目 → 数量）
    by_test_item: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "dept": self.dept,
            "dept_code": self.dept_code,
            "total_count": self.total_count,
            "confirmed_count": self.confirmed_count,
            "broken_count": self.broken_count,
            "confirmation_rate": round(self.confirmation_rate, 4),
            "avg_response_time": round(self.avg_response_time, 2) if self.avg_response_time else None,
            "avg_time_to_notify": round(self.avg_time_to_notify, 2) if self.avg_time_to_notify else None,
            "avg_time_to_acknowledge": round(self.avg_time_to_acknowledge, 2) if self.avg_time_to_acknowledge else None,
            "avg_time_to_handle": round(self.avg_time_to_handle, 2) if self.avg_time_to_handle else None,
            "timeout_count": self.timeout_count,
            "timeout_rate": round(self.timeout_rate, 4),
            "morning_count": self.morning_count,
            "afternoon_count": self.afternoon_count,
            "night_count": self.night_count,
            "holiday_count": self.holiday_count,
            "normal_count": self.normal_count,
            "warning_count": self.warning_count,
            "serious_count": self.serious_count,
            "critical_count": self.critical_count,
            "by_test_item": self.by_test_item,
        }


@dataclass
class TestItemStatistics:
    """
    检验项目维度统计结果
    """
    test_item: str
    total_count: int = 0
    confirmed_count: int = 0
    broken_count: int = 0
    confirmation_rate: float = 0.0
    avg_response_time: Optional[float] = None
    timeout_count: int = 0
    timeout_rate: float = 0.0

    # 按科室统计（科室 → 数量）
    by_dept: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "test_item": self.test_item,
            "total_count": self.total_count,
            "confirmed_count": self.confirmed_count,
            "broken_count": self.broken_count,
            "confirmation_rate": round(self.confirmation_rate, 4),
            "avg_response_time": round(self.avg_response_time, 2) if self.avg_response_time else None,
            "timeout_count": self.timeout_count,
            "timeout_rate": round(self.timeout_rate, 4),
            "by_dept": self.by_dept,
        }


@dataclass
class TimePeriodStatistics:
    """
    时段维度统计结果
    """
    time_period: TimePeriod
    period_name: str
    total_count: int = 0
    confirmed_count: int = 0
    broken_count: int = 0
    confirmation_rate: float = 0.0
    avg_response_time: Optional[float] = None
    timeout_count: int = 0
    timeout_rate: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "time_period": self.time_period.value,
            "period_name": self.period_name,
            "total_count": self.total_count,
            "confirmed_count": self.confirmed_count,
            "broken_count": self.broken_count,
            "confirmation_rate": round(self.confirmation_rate, 4),
            "avg_response_time": round(self.avg_response_time, 2) if self.avg_response_time else None,
            "timeout_count": self.timeout_count,
            "timeout_rate": round(self.timeout_rate, 4),
        }


@dataclass
class WeekdayStatistics:
    """
    星期维度统计结果
    """
    weekday: str  # 星期一 ~ 星期日
    weekday_num: int  # 0=周一, 6=周日
    total_count: int = 0
    confirmed_count: int = 0
    broken_count: int = 0
    confirmation_rate: float = 0.0
    avg_response_time: Optional[float] = None
    timeout_count: int = 0
    timeout_rate: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "weekday": self.weekday,
            "weekday_num": self.weekday_num,
            "total_count": self.total_count,
            "confirmed_count": self.confirmed_count,
            "broken_count": self.broken_count,
            "confirmation_rate": round(self.confirmation_rate, 4),
            "avg_response_time": round(self.avg_response_time, 2) if self.avg_response_time else None,
            "timeout_count": self.timeout_count,
            "timeout_rate": round(self.timeout_rate, 4),
        }


@dataclass
class OverallStatistics:
    """
    整体统计结果
    """
    total_count: int = 0
    confirmed_count: int = 0
    broken_count: int = 0
    confirmation_rate: float = 0.0
    avg_response_time: Optional[float] = None
    avg_time_to_notify: Optional[float] = None
    avg_time_to_acknowledge: Optional[float] = None
    avg_time_to_handle: Optional[float] = None
    timeout_count: int = 0
    timeout_rate: float = 0.0

    # 严重等级分布
    normal_count: int = 0
    warning_count: int = 0
    serious_count: int = 0
    critical_count: int = 0

    # 状态分布
    pending_count: int = 0
    notified_count: int = 0
    acknowledged_count: int = 0
    handled_count: int = 0

    # 涉及的科室数/检验项目数
    unique_depts: int = 0
    unique_test_items: int = 0

    # 按时段和星期
    by_time_period: Dict[str, Dict] = field(default_factory=dict)
    by_weekday: Dict[str, Dict] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "total_count": self.total_count,
            "confirmed_count": self.confirmed_count,
            "broken_count": self.broken_count,
            "confirmation_rate": round(self.confirmation_rate, 4),
            "avg_response_time": round(self.avg_response_time, 2) if self.avg_response_time else None,
            "avg_time_to_notify": round(self.avg_time_to_notify, 2) if self.avg_time_to_notify else None,
            "avg_time_to_acknowledge": round(self.avg_time_to_acknowledge, 2) if self.avg_time_to_acknowledge else None,
            "avg_time_to_handle": round(self.avg_time_to_handle, 2) if self.avg_time_to_handle else None,
            "timeout_count": self.timeout_count,
            "timeout_rate": round(self.timeout_rate, 4),
            "normal_count": self.normal_count,
            "warning_count": self.warning_count,
            "serious_count": self.serious_count,
            "critical_count": self.critical_count,
            "pending_count": self.pending_count,
            "notified_count": self.notified_count,
            "acknowledged_count": self.acknowledged_count,
            "handled_count": self.handled_count,
            "unique_depts": self.unique_depts,
            "unique_test_items": self.unique_test_items,
            "by_time_period": self.by_time_period,
            "by_weekday": self.by_weekday,
        }


@dataclass
class ComparisonData:
    """
    同比环比数据
    """
    # 同比：与上一个周期相比（如上周vs本周）
    current_period: str
    previous_period: str
    current_value: float
    previous_value: float
    change: float  # 差值
    change_rate: float  # 变化率（百分比）
    trend: str  # "up", "down", "stable"

    def to_dict(self) -> Dict:
        return {
            "current_period": self.current_period,
            "previous_period": self.previous_period,
            "current_value": round(self.current_value, 4),
            "previous_value": round(self.previous_value, 4),
            "change": round(self.change, 4),
            "change_rate": round(self.change_rate, 4),
            "trend": self.trend,
        }


class StatisticsAnalyzer:
    """
    统计分析器
    对危急值链路数据进行多维度统计分析
    """

    # 超时阈值（分钟）
    TIMEOUT_THRESHOLD = 30.0  # 总响应时长超过30分钟算超时

    WEEKDAY_NAMES = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

    def __init__(self, timeout_threshold: float = 30.0):
        """
        初始化统计分析器

        Args:
            timeout_threshold: 超时阈值（分钟），默认30分钟
        """
        self.timeout_threshold = timeout_threshold

    def analyze(self, chains: List[ChainLink]) -> OverallStatistics:
        """
        执行完整统计分析

        Args:
            chains: 链路列表

        Returns:
            整体统计结果
        """
        if not chains:
            return OverallStatistics()

        overall = self._calc_overall(chains)
        overall.by_time_period = self._calc_by_time_period(chains)
        overall.by_weekday = self._calc_by_weekday(chains)

        return overall

    def analyze_by_dept(self, chains: List[ChainLink]) -> List[DeptStatistics]:
        """
        按科室统计

        Args:
            chains: 链路列表

        Returns:
            科室统计列表
        """
        dept_map: Dict[str, List[ChainLink]] = defaultdict(list)
        for chain in chains:
            dept_map[chain.dept].append(chain)

        results = []
        for dept, dept_chains in dept_map.items():
            stats = self._calc_dept_stats(dept, dept_chains)
            results.append(stats)

        # 按确认率升序排列（问题科室排在前面）
        results.sort(key=lambda x: x.confirmation_rate)
        return results

    def analyze_by_test_item(self, chains: List[ChainLink]) -> List[TestItemStatistics]:
        """
        按检验项目统计

        Args:
            chains: 链路列表

        Returns:
            检验项目统计列表
        """
        item_map: Dict[str, List[ChainLink]] = defaultdict(list)
        for chain in chains:
            item_map[chain.test_item].append(chain)

        results = []
        for test_item, item_chains in item_map.items():
            stats = self._calc_test_item_stats(test_item, item_chains)
            results.append(stats)

        results.sort(key=lambda x: x.confirmation_rate)
        return results

    def analyze_by_time_period(self, chains: List[ChainLink]) -> List[TimePeriodStatistics]:
        """
        按时段统计

        Args:
            chains: 链路列表

        Returns:
            时段统计列表
        """
        period_map: Dict[TimePeriod, List[ChainLink]] = defaultdict(list)
        for chain in chains:
            period = self._get_time_period(chain.report_time)
            period_map[period].append(chain)

        results = []
        for period in TimePeriod:
            period_chains = period_map.get(period, [])
            stats = self._calc_time_period_stats(period, period_chains)
            results.append(stats)

        return results

    def analyze_by_weekday(self, chains: List[ChainLink]) -> List[WeekdayStatistics]:
        """
        按星期统计

        Args:
            chains: 链路列表

        Returns:
            星期统计列表（周一到周日）
        """
        weekday_map: Dict[int, List[ChainLink]] = defaultdict(list)
        for chain in chains:
            wd = chain.report_time.weekday()
            weekday_map[wd].append(chain)

        results = []
        for wd in range(7):
            wd_chains = weekday_map.get(wd, [])
            stats = self._calc_weekday_stats(wd, wd_chains)
            results.append(stats)

        return results

    def calc_comparison(
        self,
        current_chains: List[ChainLink],
        previous_chains: List[ChainLink],
        metric: str = "confirmation_rate"
    ) -> ComparisonData:
        """
        计算同比环比

        Args:
            current_chains: 当前周期链路
            previous_chains: 上一个周期链路
            metric: 比较指标（confirmation_rate/avg_response_time/timeout_rate）

        Returns:
            同比环比数据
        """
        current_stats = self.analyze(current_chains)
        previous_stats = self.analyze(previous_chains)

        current_val = self._get_metric_value(current_stats, metric)
        previous_val = self._get_metric_value(previous_stats, metric)

        change = current_val - previous_val
        try:
            change_rate = (change / previous_val * 100) if previous_val != 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            change_rate = 0.0

        if change > 0.001:
            trend = "up"
        elif change < -0.001:
            trend = "down"
        else:
            trend = "stable"

        return ComparisonData(
            current_period="本期",
            previous_period="上期",
            current_value=current_val,
            previous_value=previous_val,
            change=change,
            change_rate=change_rate,
            trend=trend,
        )

    def _calc_overall(self, chains: List[ChainLink]) -> OverallStatistics:
        """计算整体统计"""
        total = len(chains)
        if total == 0:
            return OverallStatistics()

        broken = sum(1 for c in chains if c.is_broken())
        confirmed = total - broken

        # 计算平均时长
        response_times = [c.total_time for c in chains if c.total_time is not None and not c.is_broken()]
        try:
            avg_response = sum(response_times) / len(response_times) if response_times else None
        except (TypeError, ValueError):
            avg_response = None

        notify_times = [c.time_to_notify for c in chains if c.time_to_notify is not None]
        try:
            avg_notify = sum(notify_times) / len(notify_times) if notify_times else None
        except (TypeError, ValueError):
            avg_notify = None

        ack_times = [c.time_to_acknowledge for c in chains if c.time_to_acknowledge is not None]
        try:
            avg_ack = sum(ack_times) / len(ack_times) if ack_times else None
        except (TypeError, ValueError):
            avg_ack = None

        handle_times = [c.time_to_handle for c in chains if c.time_to_handle is not None]
        try:
            avg_handle = sum(handle_times) / len(handle_times) if handle_times else None
        except (TypeError, ValueError):
            avg_handle = None

        # 超时数
        timeout_count = 0
        for c in chains:
            try:
                if not c.is_broken() and c.total_time is not None and c.total_time > self.timeout_threshold:
                    timeout_count += 1
            except (TypeError, ValueError):
                pass

        # 严重等级分布
        severity_counts = defaultdict(int)
        for c in chains:
            if c.severity is not None:
                severity_counts[c.severity] += 1

        # 状态分布
        status_counts = defaultdict(int)
        for c in chains:
            if c.status is not None:
                status_counts[c.status] += 1

        # 唯一数
        unique_depts = len(set(c.dept for c in chains if c.dept))
        unique_items = len(set(c.test_item for c in chains if c.test_item))

        confirmation_rate = 0.0
        timeout_rate = 0.0
        try:
            confirmation_rate = confirmed / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            confirmation_rate = 0.0
        try:
            timeout_rate = timeout_count / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            timeout_rate = 0.0

        return OverallStatistics(
            total_count=total,
            confirmed_count=confirmed,
            broken_count=broken,
            confirmation_rate=confirmation_rate,
            avg_response_time=avg_response,
            avg_time_to_notify=avg_notify,
            avg_time_to_acknowledge=avg_ack,
            avg_time_to_handle=avg_handle,
            timeout_count=timeout_count,
            timeout_rate=timeout_rate,
            normal_count=severity_counts.get(SeverityLevel.NORMAL, 0),
            warning_count=severity_counts.get(SeverityLevel.WARNING, 0),
            serious_count=severity_counts.get(SeverityLevel.SERIOUS, 0),
            critical_count=severity_counts.get(SeverityLevel.CRITICAL, 0),
            pending_count=status_counts.get(ChainStatus.PENDING, 0),
            notified_count=status_counts.get(ChainStatus.NOTIFIED, 0),
            acknowledged_count=status_counts.get(ChainStatus.ACKNOWLEDGED, 0),
            handled_count=status_counts.get(ChainStatus.HANDLED, 0),
            unique_depts=unique_depts,
            unique_test_items=unique_items,
        )

    def _calc_dept_stats(self, dept: str, chains: List[ChainLink]) -> DeptStatistics:
        """计算科室统计"""
        total = len(chains)
        if total == 0:
            return DeptStatistics(dept=dept, dept_code="", total_count=0)

        broken = sum(1 for c in chains if c.is_broken())
        confirmed = total - broken

        response_times = [c.total_time for c in chains if c.total_time is not None and not c.is_broken()]
        try:
            avg_response = sum(response_times) / len(response_times) if response_times else None
        except (TypeError, ValueError):
            avg_response = None

        notify_times = [c.time_to_notify for c in chains if c.time_to_notify is not None]
        try:
            avg_notify = sum(notify_times) / len(notify_times) if notify_times else None
        except (TypeError, ValueError):
            avg_notify = None

        ack_times = [c.time_to_acknowledge for c in chains if c.time_to_acknowledge is not None]
        try:
            avg_ack = sum(ack_times) / len(ack_times) if ack_times else None
        except (TypeError, ValueError):
            avg_ack = None

        handle_times = [c.time_to_handle for c in chains if c.time_to_handle is not None]
        try:
            avg_handle = sum(handle_times) / len(handle_times) if handle_times else None
        except (TypeError, ValueError):
            avg_handle = None

        timeout_count = 0
        for c in chains:
            try:
                if not c.is_broken() and c.total_time is not None and c.total_time > self.timeout_threshold:
                    timeout_count += 1
            except (TypeError, ValueError):
                pass

        # 时段分布
        morning = afternoon = night = holiday = 0
        for c in chains:
            try:
                period = self._get_time_period(c.report_time)
                if period == TimePeriod.MORNING:
                    morning += 1
                elif period == TimePeriod.AFTERNOON:
                    afternoon += 1
                elif period == TimePeriod.NIGHT:
                    night += 1
                elif period == TimePeriod.HOLIDAY:
                    holiday += 1
            except (AttributeError, TypeError):
                pass

        # 严重等级分布
        normal = warning = serious = critical = 0
        for c in chains:
            if c.severity == SeverityLevel.NORMAL:
                normal += 1
            elif c.severity == SeverityLevel.WARNING:
                warning += 1
            elif c.severity == SeverityLevel.SERIOUS:
                serious += 1
            elif c.severity == SeverityLevel.CRITICAL:
                critical += 1

        # 按检验项目统计
        by_item: Dict[str, int] = defaultdict(int)
        for c in chains:
            if c.test_item:
                by_item[c.test_item] += 1

        dept_code = chains[0].dept_code if chains and hasattr(chains[0], 'dept_code') else ""

        confirmation_rate = 0.0
        timeout_rate = 0.0
        try:
            confirmation_rate = confirmed / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            confirmation_rate = 0.0
        try:
            timeout_rate = timeout_count / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            timeout_rate = 0.0

        return DeptStatistics(
            dept=dept,
            dept_code=dept_code,
            total_count=total,
            confirmed_count=confirmed,
            broken_count=broken,
            confirmation_rate=confirmation_rate,
            avg_response_time=avg_response,
            avg_time_to_notify=avg_notify,
            avg_time_to_acknowledge=avg_ack,
            avg_time_to_handle=avg_handle,
            timeout_count=timeout_count,
            timeout_rate=timeout_rate,
            morning_count=morning,
            afternoon_count=afternoon,
            night_count=night,
            holiday_count=holiday,
            normal_count=normal,
            warning_count=warning,
            serious_count=serious,
            critical_count=critical,
            by_test_item=dict(by_item),
        )

    def _calc_test_item_stats(self, test_item: str, chains: List[ChainLink]) -> TestItemStatistics:
        """计算检验项目统计"""
        total = len(chains)
        if total == 0:
            return TestItemStatistics(test_item=test_item, total_count=0)

        broken = sum(1 for c in chains if c.is_broken())
        confirmed = total - broken

        response_times = [c.total_time for c in chains if c.total_time is not None and not c.is_broken()]
        try:
            avg_response = sum(response_times) / len(response_times) if response_times else None
        except (TypeError, ValueError):
            avg_response = None

        timeout_count = 0
        for c in chains:
            try:
                if not c.is_broken() and c.total_time is not None and c.total_time > self.timeout_threshold:
                    timeout_count += 1
            except (TypeError, ValueError):
                pass

        # 按科室统计
        by_dept: Dict[str, int] = defaultdict(int)
        for c in chains:
            if c.dept:
                by_dept[c.dept] += 1

        confirmation_rate = 0.0
        timeout_rate = 0.0
        try:
            confirmation_rate = confirmed / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            confirmation_rate = 0.0
        try:
            timeout_rate = timeout_count / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            timeout_rate = 0.0

        return TestItemStatistics(
            test_item=test_item,
            total_count=total,
            confirmed_count=confirmed,
            broken_count=broken,
            confirmation_rate=confirmation_rate,
            avg_response_time=avg_response,
            timeout_count=timeout_count,
            timeout_rate=timeout_rate,
            by_dept=dict(by_dept),
        )

    def _calc_time_period_stats(self, period: TimePeriod, chains: List[ChainLink]) -> TimePeriodStatistics:
        """计算时段统计"""
        total = len(chains)
        if total == 0:
            period_name = {
                TimePeriod.MORNING: "上午 (8:00-12:00)",
                TimePeriod.AFTERNOON: "下午 (12:00-18:00)",
                TimePeriod.NIGHT: "夜班 (18:00-次日8:00)",
                TimePeriod.HOLIDAY: "假日",
            }.get(period, period.value)
            return TimePeriodStatistics(
                time_period=period,
                period_name=period_name,
                total_count=0,
            )

        broken = sum(1 for c in chains if c.is_broken())
        confirmed = total - broken

        response_times = [c.total_time for c in chains if c.total_time is not None and not c.is_broken()]
        try:
            avg_response = sum(response_times) / len(response_times) if response_times else None
        except (TypeError, ValueError):
            avg_response = None

        timeout_count = 0
        for c in chains:
            try:
                if not c.is_broken() and c.total_time is not None and c.total_time > self.timeout_threshold:
                    timeout_count += 1
            except (TypeError, ValueError):
                pass

        period_name = {
            TimePeriod.MORNING: "上午 (8:00-12:00)",
            TimePeriod.AFTERNOON: "下午 (12:00-18:00)",
            TimePeriod.NIGHT: "夜班 (18:00-次日8:00)",
            TimePeriod.HOLIDAY: "假日",
        }.get(period, period.value)

        confirmation_rate = 0.0
        timeout_rate = 0.0
        try:
            confirmation_rate = confirmed / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            confirmation_rate = 0.0
        try:
            timeout_rate = timeout_count / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            timeout_rate = 0.0

        return TimePeriodStatistics(
            time_period=period,
            period_name=period_name,
            total_count=total,
            confirmed_count=confirmed,
            broken_count=broken,
            confirmation_rate=confirmation_rate,
            avg_response_time=avg_response,
            timeout_count=timeout_count,
            timeout_rate=timeout_rate,
        )

    def _calc_weekday_stats(self, weekday_num: int, chains: List[ChainLink]) -> WeekdayStatistics:
        """计算星期统计"""
        total = len(chains)

        # 安全获取星期名称
        try:
            weekday_name = self.WEEKDAY_NAMES[weekday_num] if 0 <= weekday_num < len(self.WEEKDAY_NAMES) else f"星期{weekday_num}"
        except (TypeError, IndexError):
            weekday_name = f"星期{weekday_num}"

        if total == 0:
            return WeekdayStatistics(
                weekday=weekday_name,
                weekday_num=weekday_num,
                total_count=0,
            )

        broken = sum(1 for c in chains if c.is_broken())
        confirmed = total - broken

        response_times = [c.total_time for c in chains if c.total_time is not None and not c.is_broken()]
        try:
            avg_response = sum(response_times) / len(response_times) if response_times else None
        except (TypeError, ValueError):
            avg_response = None

        timeout_count = 0
        for c in chains:
            try:
                if not c.is_broken() and c.total_time is not None and c.total_time > self.timeout_threshold:
                    timeout_count += 1
            except (TypeError, ValueError):
                pass

        confirmation_rate = 0.0
        timeout_rate = 0.0
        try:
            confirmation_rate = confirmed / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            confirmation_rate = 0.0
        try:
            timeout_rate = timeout_count / total if total > 0 else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            timeout_rate = 0.0

        return WeekdayStatistics(
            weekday=weekday_name,
            weekday_num=weekday_num,
            total_count=total,
            confirmed_count=confirmed,
            broken_count=broken,
            confirmation_rate=confirmation_rate,
            avg_response_time=avg_response,
            timeout_count=timeout_count,
            timeout_rate=timeout_rate,
        )

    def _calc_by_time_period(self, chains: List[ChainLink]) -> Dict[str, Dict]:
        """计算按时段分布"""
        results = self.analyze_by_time_period(chains)
        return {r.time_period.value: r.to_dict() for r in results}

    def _calc_by_weekday(self, chains: List[ChainLink]) -> Dict[str, Dict]:
        """计算按星期分布"""
        results = self.analyze_by_weekday(chains)
        return {r.weekday: r.to_dict() for r in results}

    def _get_time_period(self, report_time: datetime) -> TimePeriod:
        """获取时段"""
        if report_time.weekday() >= 5:
            return TimePeriod.HOLIDAY

        hour = report_time.hour
        if 8 <= hour < 12:
            return TimePeriod.MORNING
        elif 12 <= hour < 18:
            return TimePeriod.AFTERNOON
        else:
            return TimePeriod.NIGHT

    def _get_metric_value(self, stats: OverallStatistics, metric: str) -> float:
        """获取指标值"""
        mapping = {
            "confirmation_rate": stats.confirmation_rate,
            "avg_response_time": stats.avg_response_time or 0.0,
            "timeout_rate": stats.timeout_rate,
            "broken_count": float(stats.broken_count),
            "timeout_count": float(stats.timeout_count),
        }
        return mapping.get(metric, 0.0)

    def generate_summary_table(self, chains: List[ChainLink]) -> List[List]:
        """
        生成汇总表格数据（适合CLI/HTML展示）

        Returns:
            二维列表，第一行为表头
        """
        overall = self.analyze(chains)
        dept_stats = self.analyze_by_dept(chains)
        item_stats = self.analyze_by_test_item(chains)

        rows = []

        # 整体概览
        rows.append(["【整体概览】"])
        rows.append(["指标", "数值"])
        rows.append(["总危急值数", str(overall.total_count)])
        rows.append(["已确认数", str(overall.confirmed_count)])
        rows.append(["断链数", str(overall.broken_count)])
        rows.append(["确认率", f"{overall.confirmation_rate:.1%}"])
        rows.append(["平均响应时长", f"{overall.avg_response_time:.1f}分钟" if overall.avg_response_time else "N/A"])
        rows.append(["超时数", str(overall.timeout_count)])
        rows.append(["超时率", f"{overall.timeout_rate:.1%}"])
        rows.append([])

        # 科室排名（按确认率升序，问题科室在前）
        rows.append(["【科室排名】（确认率升序）"])
        rows.append(["科室", "总数", "确认数", "断链数", "确认率", "平均时长", "超时数", "超时率"])
        for ds in dept_stats:
            rows.append([
                ds.dept,
                str(ds.total_count),
                str(ds.confirmed_count),
                str(ds.broken_count),
                f"{ds.confirmation_rate:.1%}",
                f"{ds.avg_response_time:.1f}分钟" if ds.avg_response_time else "N/A",
                str(ds.timeout_count),
                f"{ds.timeout_rate:.1%}",
            ])
        rows.append([])

        # 检验项目排名
        rows.append(["【检验项目排名】（确认率升序）"])
        rows.append(["检验项目", "总数", "确认数", "断链数", "确认率", "平均时长", "超时数", "超时率"])
        for ts in item_stats:
            rows.append([
                ts.test_item,
                str(ts.total_count),
                str(ts.confirmed_count),
                str(ts.broken_count),
                f"{ts.confirmation_rate:.1%}",
                f"{ts.avg_response_time:.1f}分钟" if ts.avg_response_time else "N/A",
                str(ts.timeout_count),
                f"{ts.timeout_rate:.1%}",
            ])

        return rows
