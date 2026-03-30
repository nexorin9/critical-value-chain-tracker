"""
断点检测器模块
检测危急值链路中的响应超时断点，并标记严重等级
支持按科室/检验项目/时段设定差异化阈值
"""

from dataclasses import dataclass, field
from datetime import datetime, time
from enum import Enum
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

from .models import (
    ChainLink,
    ChainStatus,
    SeverityLevel,
    ThresholdConfig,
)


class TimePeriod(Enum):
    """时段枚举"""
    MORNING = "MORNING"       # 上午 (8:00-12:00)
    AFTERNOON = "AFTERNOON"   # 下午 (12:00-18:00)
    NIGHT = "NIGHT"           # 夜班 (18:00-次日8:00)
    HOLIDAY = "HOLIDAY"      # 假日


class BreakpointType(Enum):
    """断点类型"""
    NOTIFIED_TIMEOUT = "NOTIFIED_TIMEOUT"           # 通知超时
    ACKNOWLEDGED_TIMEOUT = "ACKNOWLEDGED_TIMEOUT"  # 确认超时
    HANDLED_TIMEOUT = "HANDLED_TIMEOUT"             # 处理超时
    BROKEN_CHAIN = "BROKEN_CHAIN"                  # 断链（完全无确认）
    TOTAL_TIMEOUT = "TOTAL_TIMEOUT"                 # 总时长超时


@dataclass
class Breakpoint:
    """
    断点信息
    记录链路中发现的超时断点
    """
    chain: ChainLink                           # 关联的链路
    breakpoint_type: BreakpointType            # 断点类型
    expected_time: float                        # 期望时长（分钟）
    actual_time: float                          # 实际时长（分钟）
    overtime: float                             # 超时时长（分钟）
    severity: SeverityLevel                     # 严重等级
    dept: str                                   # 科室
    test_item: str                             # 检验项目
    report_time: datetime                      # 报告时间
    time_period: TimePeriod                    # 时段
    message: str = ""                          # 描述信息


@dataclass
class DeptThresholdOverride:
    """
    科室阈值覆盖配置
    用于为特定科室设置差异化响应阈值
    """
    dept_code: str                             # 科室编码
    notified_threshold: float                   # 通知阈值（分钟）
    acknowledged_threshold: float               # 确认阈值（分钟）
    handled_threshold: float                    # 处理阈值（分钟）


@dataclass
class TimePeriodThresholdOverride:
    """
    时段阈值覆盖配置
    用于为不同时段设置差异化响应阈值
    """
    time_period: TimePeriod                    # 时段
    notified_threshold: float                   # 通知阈值（分钟）
    acknowledged_threshold: float               # 确认阈值（分钟）
    handled_threshold: float                   # 处理阈值（分钟）


class BreakpointDetector:
    """
    断点检测器
    检测危急值链路中的响应超时断点
    """

    # 默认阈值（分钟）
    DEFAULT_NOTIFIED_THRESHOLD = 5.0
    DEFAULT_ACKNOWLEDGED_THRESHOLD = 15.0
    DEFAULT_HANDLED_THRESHOLD = 30.0

    # 严重等级判定
    WARNING_THRESHOLD = 1.5    # 超时1.5倍以上为警告
    SERIOUS_THRESHOLD = 2.0   # 超时2倍以上为严重
    CRITICAL_THRESHOLD = 3.0   # 超时3倍以上为危急

    def __init__(
        self,
        threshold_config: Optional[ThresholdConfig] = None,
        dept_overrides: Optional[List[DeptThresholdOverride]] = None,
        period_overrides: Optional[List[TimePeriodThresholdOverride]] = None,
    ):
        """
        初始化断点检测器

        Args:
            threshold_config: 阈值配置（可选，默认使用内置配置）
            dept_overrides: 科室阈值覆盖列表
            period_overrides: 时段阈值覆盖列表
        """
        self.threshold_config = threshold_config or self._create_default_config()
        self.dept_overrides = self._build_dept_override_map(dept_overrides or [])
        self.period_overrides = self._build_period_override_map(period_overrides or [])

    def _create_default_config(self) -> ThresholdConfig:
        """创建默认阈值配置"""
        return ThresholdConfig(
            notified_threshold=self.DEFAULT_NOTIFIED_THRESHOLD,
            acknowledged_threshold=self.DEFAULT_ACKNOWLEDGED_THRESHOLD,
            handled_threshold=self.DEFAULT_HANDLED_THRESHOLD,
        )

    def _build_dept_override_map(
        self,
        overrides: List[DeptThresholdOverride]
    ) -> Dict[str, DeptThresholdOverride]:
        """构建科室覆盖映射"""
        return {o.dept_code: o for o in overrides}

    def _build_period_override_map(
        self,
        overrides: List[TimePeriodThresholdOverride]
    ) -> Dict[TimePeriod, TimePeriodThresholdOverride]:
        """构建时段覆盖映射"""
        return {o.time_period: o for o in overrides}

    def detect_breakpoints(
        self,
        chains: List[ChainLink]
    ) -> List[Breakpoint]:
        """
        检测链路中的断点

        Args:
            chains: 链路列表

        Returns:
            断点列表
        """
        breakpoints = []
        for chain in chains:
            chain_breakpoints = self._detect_chain_breakpoints(chain)
            breakpoints.extend(chain_breakpoints)
        return breakpoints

    def _detect_chain_breakpoints(self, chain: ChainLink) -> List[Breakpoint]:
        """
        检测单条链路的断点

        Args:
            chain: 链路

        Returns:
            断点列表
        """
        breakpoints = []
        time_period = self._get_time_period(chain.report_time)
        thresholds = self._get_effective_thresholds(chain.dept_code, chain.test_item, time_period)

        # 1. 检测断链（完全无确认）
        if chain.is_broken():
            bp = self._create_broken_chain_breakpoint(chain, time_period)
            breakpoints.append(bp)
            return breakpoints  # 断链无需继续检测

        # 2. 检测通知超时
        if chain.time_to_notify is not None:
            if chain.time_to_notify > thresholds[0]:
                bp = self._create_timeout_breakpoint(
                    chain=chain,
                    breakpoint_type=BreakpointType.NOTIFIED_TIMEOUT,
                    expected_time=thresholds[0],
                    actual_time=chain.time_to_notify,
                    time_period=time_period,
                )
                breakpoints.append(bp)

        # 3. 检测确认超时
        if chain.time_to_acknowledge is not None:
            if chain.time_to_acknowledge > thresholds[1]:
                bp = self._create_timeout_breakpoint(
                    chain=chain,
                    breakpoint_type=BreakpointType.ACKNOWLEDGED_TIMEOUT,
                    expected_time=thresholds[1],
                    actual_time=chain.time_to_acknowledge,
                    time_period=time_period,
                )
                breakpoints.append(bp)

        # 4. 检测处理超时
        if chain.time_to_handle is not None:
            if chain.time_to_handle > thresholds[2]:
                bp = self._create_timeout_breakpoint(
                    chain=chain,
                    breakpoint_type=BreakpointType.HANDLED_TIMEOUT,
                    expected_time=thresholds[2],
                    actual_time=chain.time_to_handle,
                    time_period=time_period,
                )
                breakpoints.append(bp)

        # 5. 检测总时长超时
        if chain.total_time is not None:
            total_threshold = thresholds[0] + thresholds[1] + thresholds[2]
            if chain.total_time > total_threshold:
                bp = self._create_timeout_breakpoint(
                    chain=chain,
                    breakpoint_type=BreakpointType.TOTAL_TIMEOUT,
                    expected_time=total_threshold,
                    actual_time=chain.total_time,
                    time_period=time_period,
                )
                breakpoints.append(bp)

        return breakpoints

    def _get_time_period(self, report_time: datetime) -> TimePeriod:
        """
        获取时段

        Args:
            report_time: 报告时间

        Returns:
            时段
        """
        # 简单判断是否为周末（实际应用中应考虑法定节假日）
        if report_time.weekday() >= 5:  # 周六、周日
            return TimePeriod.HOLIDAY

        hour = report_time.hour
        if 8 <= hour < 12:
            return TimePeriod.MORNING
        elif 12 <= hour < 18:
            return TimePeriod.AFTERNOON
        else:
            return TimePeriod.NIGHT

    def _get_effective_thresholds(
        self,
        dept_code: str,
        test_item: str,
        time_period: TimePeriod,
    ) -> Tuple[float, float, float]:
        """
        获取有效的阈值配置（考虑科室和时段覆盖）

        Args:
            dept_code: 科室编码
            test_item: 检验项目
            time_period: 时段

        Returns:
            (通知阈值, 确认阈值, 处理阈值)
        """
        # 默认阈值
        notified = self.threshold_config.notified_threshold
        acknowledged = self.threshold_config.acknowledged_threshold
        handled = self.threshold_config.handled_threshold

        # 应用科室覆盖
        if dept_code in self.dept_overrides:
            override = self.dept_overrides[dept_code]
            notified = override.notified_threshold
            acknowledged = override.acknowledged_threshold
            handled = override.handled_threshold

        # 应用时段覆盖
        if time_period in self.period_overrides:
            override = self.period_overrides[time_period]
            notified = override.notified_threshold
            acknowledged = override.acknowledged_threshold
            handled = override.handled_threshold

        return (notified, acknowledged, handled)

    def _create_broken_chain_breakpoint(
        self,
        chain: ChainLink,
        time_period: TimePeriod,
    ) -> Breakpoint:
        """
        创建断链断点

        Args:
            chain: 链路
            time_period: 时段

        Returns:
            断点
        """
        return Breakpoint(
            chain=chain,
            breakpoint_type=BreakpointType.BROKEN_CHAIN,
            expected_time=0,
            actual_time=chain.total_time or 0,
            overtime=chain.total_time or 0,
            severity=SeverityLevel.CRITICAL,
            dept=chain.dept,
            test_item=chain.test_item,
            report_time=chain.report_time,
            time_period=time_period,
            message=f"断链：{chain.dept}/{chain.test_item} 危急值发出后无确认记录",
        )

    def _create_timeout_breakpoint(
        self,
        chain: ChainLink,
        breakpoint_type: BreakpointType,
        expected_time: float,
        actual_time: float,
        time_period: TimePeriod,
    ) -> Breakpoint:
        """
        创建超时断点

        Args:
            chain: 链路
            breakpoint_type: 断点类型
            expected_time: 期望时长
            actual_time: 实际时长
            time_period: 时段

        Returns:
            断点
        """
        overtime = actual_time - expected_time
        severity = self._calculate_severity(expected_time, actual_time)

        type_name = {
            BreakpointType.NOTIFIED_TIMEOUT: "通知",
            BreakpointType.ACKNOWLEDGED_TIMEOUT: "确认",
            BreakpointType.HANDLED_TIMEOUT: "处理",
            BreakpointType.TOTAL_TIMEOUT: "总时长",
        }.get(breakpoint_type, "未知")

        return Breakpoint(
            chain=chain,
            breakpoint_type=breakpoint_type,
            expected_time=expected_time,
            actual_time=actual_time,
            overtime=overtime,
            severity=severity,
            dept=chain.dept,
            test_item=chain.test_item,
            report_time=chain.report_time,
            time_period=time_period,
            message=f"{chain.dept}/{chain.test_item} {type_name}超时：期望{expected_time:.1f}分钟，实际{actual_time:.1f}分钟，超时{overtime:.1f}分钟",
        )

    def _calculate_severity(
        self,
        expected_time: float,
        actual_time: float,
    ) -> SeverityLevel:
        """
        计算严重等级

        Args:
            expected_time: 期望时长
            actual_time: 实际时长

        Returns:
            严重等级
        """
        if expected_time <= 0:
            return SeverityLevel.CRITICAL

        ratio = actual_time / expected_time

        if ratio >= self.CRITICAL_THRESHOLD:
            return SeverityLevel.CRITICAL
        elif ratio >= self.SERIOUS_THRESHOLD:
            return SeverityLevel.SERIOUS
        elif ratio >= self.WARNING_THRESHOLD:
            return SeverityLevel.WARNING
        else:
            return SeverityLevel.NORMAL

    def get_breakpoint_statistics(
        self,
        breakpoints: List[Breakpoint],
    ) -> Dict:
        """
        获取断点统计信息

        Args:
            breakpoints: 断点列表

        Returns:
            统计信息字典
        """
        if not breakpoints:
            return {
                "total_breakpoints": 0,
                "by_type": {},
                "by_severity": {},
                "by_dept": {},
                "by_time_period": {},
            }

        # 按类型统计
        by_type = defaultdict(int)
        for bp in breakpoints:
            by_type[bp.breakpoint_type.value] += 1

        # 按严重等级统计
        by_severity = defaultdict(int)
        for bp in breakpoints:
            by_severity[bp.severity.value] += 1

        # 按科室统计
        by_dept = defaultdict(int)
        for bp in breakpoints:
            by_dept[bp.dept] += 1

        # 按时段统计
        by_period = defaultdict(int)
        for bp in breakpoints:
            by_period[bp.time_period.value] += 1

        return {
            "total_breakpoints": len(breakpoints),
            "by_type": dict(by_type),
            "by_severity": dict(by_severity),
            "by_dept": dict(by_dept),
            "by_time_period": dict(by_period),
        }

    def filter_breakpoints_by_dept(
        self,
        breakpoints: List[Breakpoint],
        dept: str,
    ) -> List[Breakpoint]:
        """按科室过滤断点"""
        return [bp for bp in breakpoints if bp.dept == dept]

    def filter_breakpoints_by_severity(
        self,
        breakpoints: List[Breakpoint],
        severity: SeverityLevel,
    ) -> List[Breakpoint]:
        """按严重等级过滤断点"""
        return [bp for bp in breakpoints if bp.severity == severity]

    def filter_breakpoints_by_time_period(
        self,
        breakpoints: List[Breakpoint],
        time_period: TimePeriod,
    ) -> List[Breakpoint]:
        """按时段过滤断点"""
        return [bp for bp in breakpoints if bp.time_period == time_period]


class DepartmentBreakpointDetector(BreakpointDetector):
    """
    科室维度的断点检测器
    支持更细粒度的科室阈值配置
    """

    def __init__(self, dept_thresholds: Dict[str, Dict[str, float]], **kwargs):
        """
        初始化科室维度断点检测器

        Args:
            dept_thresholds: 科室阈值配置
                             格式: {dept_code: {"notified": 5, "acknowledged": 15, "handled": 30}}
        """
        self.dept_thresholds = dept_thresholds
        super().__init__(**kwargs)

    def _get_effective_thresholds(
        self,
        dept_code: str,
        test_item: str,
        time_period: TimePeriod,
    ) -> Tuple[float, float, float]:
        """获取有效的阈值配置（优先使用科室配置）"""
        # 优先使用科室维度的阈值
        if dept_code in self.dept_thresholds:
            thresholds = self.dept_thresholds[dept_code]
            return (
                thresholds.get("notified", self.threshold_config.notified_threshold),
                thresholds.get("acknowledged", self.threshold_config.acknowledged_threshold),
                thresholds.get("handled", self.threshold_config.handled_threshold),
            )

        # 回退到父类逻辑
        return super()._get_effective_thresholds(dept_code, test_item, time_period)


class TimePeriodBreakpointDetector(BreakpointDetector):
    """
    时段维度的断点检测器
    支持更细粒度的时段阈值配置
    """

    def __init__(self, period_thresholds: Dict[str, Dict[str, float]], **kwargs):
        """
        初始化时段维度断点检测器

        Args:
            period_thresholds: 时段阈值配置
                               格式: {"MORNING": {"notified": 5, "acknowledged": 15, "handled": 30}}
        """
        self.period_thresholds = period_thresholds
        super().__init__(**kwargs)

    def _get_effective_thresholds(
        self,
        dept_code: str,
        test_item: str,
        time_period: TimePeriod,
    ) -> Tuple[float, float, float]:
        """获取有效的阈值配置（优先使用时段配置）"""
        # 优先使用时段维度的阈值
        period_key = time_period.value
        if period_key in self.period_thresholds:
            thresholds = self.period_thresholds[period_key]
            return (
                thresholds.get("notified", self.threshold_config.notified_threshold),
                thresholds.get("acknowledged", self.threshold_config.acknowledged_threshold),
                thresholds.get("handled", self.threshold_config.handled_threshold),
            )

        # 回退到父类逻辑
        return super()._get_effective_thresholds(dept_code, test_item, time_period)
