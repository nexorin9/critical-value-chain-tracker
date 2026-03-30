"""
数据模型模块
定义危急值链路追踪的核心数据模型
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class ChainStatus(Enum):
    """链路状态机：PENDING → NOTIFIED → ACKNOWLEDGED → HANDLED"""
    PENDING = "PENDING"        # 待通知
    NOTIFIED = "NOTIFIED"      # 已通知
    ACKNOWLEDGED = "ACKNOWLEDGED"  # 已确认
    HANDLED = "HANDLED"        # 已处理


class SeverityLevel(Enum):
    """严重等级"""
    NORMAL = "NORMAL"          # 正常
    WARNING = "WARNING"        # 警告
    SERIOUS = "SERIOUS"       # 严重
    CRITICAL = "CRITICAL"     # 危急


@dataclass
class CriticalValueEvent:
    """
    危急值发出事件
    来自检验系统（LIS）的危急值推送记录
    """
    patient_id: str                    # 患者ID
    patient_name: str                  # 患者姓名
    test_item: str                     # 检验项目
    critical_value: str                # 危急值
    unit: str                           # 单位
    reference_range: str                # 参考范围
    dept: str                           # 科室（开单科室）
    dept_code: str                     # 科室编码
    specimen_type: str                 # 标本类型
    order_no: str                       # 检验单号
    report_time: datetime              # 报告时间（危急值发出时间）
    lab_code: str                       # 检验系统编码
    lab_operator: str                   # 检验操作员

    def __hash__(self):
        return hash((self.patient_id, self.test_item, self.report_time))


@dataclass
class ConfirmationEvent:
    """
    确认事件
    来自HIS的危急值确认记录
    """
    patient_id: str                    # 患者ID
    test_item: str                     # 检验项目
    critical_value: str                # 危急值
    report_time: datetime              # 原报告时间（关联键）
    confirmer: str                     # 确认人
    confirmer_role: str                # 确认人角色（医生/护士/技师）
    confirm_time: datetime             # 确认时间
    confirm_method: str                # 确认方式（电话/当面/系统）
    dept: str                           # 确认科室
    dept_code: str                     # 科室编码
    action_taken: str                  # 已采取行动
    notes: str = ""                     # 备注

    def __hash__(self):
        return hash((self.patient_id, self.test_item, self.report_time, self.confirm_time))


@dataclass
class ChainLink:
    """
    危急值链路
    将发出事件和确认事件串联为完整链路
    """
    patient_id: str                    # 患者ID
    patient_name: str                  # 患者姓名
    test_item: str                     # 检验项目
    critical_value: str                # 危急值
    dept: str                           # 科室
    dept_code: str                     # 科室编码

    # 发出事件
    report_time: datetime             # 危急值发出时间
    lab_operator: str                  # 检验操作员

    # 确认事件（可选，未确认时为None）
    confirmer: Optional[str] = None
    confirmer_role: Optional[str] = None
    confirm_time: Optional[datetime] = None
    confirm_method: Optional[str] = None
    action_taken: Optional[str] = None

    # 链路状态
    status: ChainStatus = ChainStatus.PENDING
    severity: SeverityLevel = SeverityLevel.NORMAL

    # 时间间隔（分钟）
    time_to_notify: Optional[float] = None     # 发出到通知时长
    time_to_acknowledge: Optional[float] = None # 通知到确认时长
    time_to_handle: Optional[float] = None       # 确认到处理时长
    total_time: Optional[float] = None           # 总时长

    # 元数据
    order_no: str = ""                    # 检验单号
    lab_code: str = ""                     # 检验系统编码
    notes: str = ""                        # 备注

    def is_broken(self) -> bool:
        """判断链路是否断裂（只有发出无确认）"""
        return self.confirm_time is None

    def get_time_gaps(self) -> dict:
        """获取时间间隔字典"""
        return {
            "time_to_notify": self.time_to_notify,
            "time_to_acknowledge": self.time_to_acknowledge,
            "time_to_handle": self.time_to_handle,
            "total_time": self.total_time
        }


@dataclass
class ThresholdConfig:
    """
    响应时长阈值配置
    按科室/检验项目可覆盖
    """
    # 各状态的标准响应时长（分钟）
    notified_threshold: float = 5.0       # NOTIFIED ≤ 5min
    acknowledged_threshold: float = 15.0  # ACKNOWLEDGED ≤ 15min
    handled_threshold: float = 30.0      # HANDLED ≤ 30min

    # 科室维度的阈值覆盖（科室编码 → 阈值配置）
    dept_overrides: dict = field(default_factory=dict)

    # 检验项目维度的阈值覆盖（检验项目 → 阈值配置）
    item_overrides: dict = field(default_factory=dict)

    def get_threshold(self, dept_code: str = None, test_item: str = None) -> tuple:
        """获取适用的阈值配置"""
        # 优先使用科室覆盖
        if dept_code and dept_code in self.dept_overrides:
            override = self.dept_overrides[dept_code]
            return (
                override.get("notified_threshold", self.notified_threshold),
                override.get("acknowledged_threshold", self.acknowledged_threshold),
                override.get("handled_threshold", self.handled_threshold)
            )
        # 其次使用项目覆盖
        if test_item and test_item in self.item_overrides:
            override = self.item_overrides[test_item]
            return (
                override.get("notified_threshold", self.notified_threshold),
                override.get("acknowledged_threshold", self.acknowledged_threshold),
                override.get("handled_threshold", self.handled_threshold)
            )
        # 默认阈值
        return (self.notified_threshold, self.acknowledged_threshold, self.handled_threshold)


@dataclass
class StatisticsResult:
    """
    统计分析结果
    """
    dept: str                            # 科室
    test_item: str                       # 检验项目
    total_count: int                     # 总数
    confirmed_count: int                  # 已确认数
    broken_count: int                     # 断链数
    confirmation_rate: float              # 确认率
    avg_response_time: Optional[float]   # 平均响应时长（分钟）
    timeout_count: int                   # 超时数
    timeout_rate: float                  # 超时率

    # 按时段统计
    morning_count: int = 0               # 上午（8-12点）
    afternoon_count: int = 0             # 下午（12-18点）
    night_count: int = 0                 # 夜班（18-8点）

    # 按星期统计
    weekday: str = ""                    # 星期几


@dataclass
class DataFieldMapping:
    """
    字段映射配置
    应对不同HIS系统的字段名差异
    """
    # 危急值事件字段映射
    cv_patient_id: str = "patient_id"
    cv_patient_name: str = "patient_name"
    cv_test_item: str = "test_item"
    cv_critical_value: str = "critical_value"
    cv_unit: str = "unit"
    cv_reference_range: str = "reference_range"
    cv_dept: str = "dept"
    cv_dept_code: str = "dept_code"
    cv_specimen_type: str = "specimen_type"
    cv_order_no: str = "order_no"
    cv_report_time: str = "report_time"
    cv_lab_code: str = "lab_code"
    cv_lab_operator: str = "lab_operator"

    # 确认事件字段映射
    ce_patient_id: str = "patient_id"
    ce_test_item: str = "test_item"
    ce_critical_value: str = "critical_value"
    ce_report_time: str = "report_time"
    ce_confirmer: str = "confirmer"
    ce_confirmer_role: str = "confirmer_role"
    ce_confirm_time: str = "confirm_time"
    ce_confirm_method: str = "confirm_method"
    ce_dept: str = "dept"
    ce_dept_code: str = "dept_code"
    ce_action_taken: str = "action_taken"
    ce_notes: str = "notes"