"""
断点检测器单元测试
"""

import pytest
from datetime import datetime, timedelta

from src.models import (
    CriticalValueEvent,
    ConfirmationEvent,
    ChainLink,
    ChainStatus,
    SeverityLevel,
    ThresholdConfig,
)
from src.breakpoint_detector import (
    BreakpointDetector,
    BreakpointType,
    Breakpoint,
    DeptThresholdOverride,
    TimePeriodThresholdOverride,
    TimePeriod,
    DepartmentBreakpointDetector,
    TimePeriodBreakpointDetector,
)


class TestBreakpointDetector:
    """测试基础断点检测器"""

    @pytest.fixture
    def detector(self):
        """创建断点检测器实例"""
        return BreakpointDetector()

    @pytest.fixture
    def normal_chain(self):
        """创建正常链路（快速响应）"""
        return ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            confirm_method="电话",
            action_taken="已处理",
            status=ChainStatus.NOTIFIED,
            severity=SeverityLevel.NORMAL,
            time_to_notify=3.0,
            total_time=3.0,
        )

    @pytest.fixture
    def timeout_chain(self):
        """创建超时链路"""
        return ChainLink(
            patient_id="P002",
            patient_name="李四",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 20, 0),
            confirm_method="电话",
            action_taken="已处理",
            status=ChainStatus.ACKNOWLEDGED,
            severity=SeverityLevel.SERIOUS,
            time_to_notify=20.0,
            time_to_acknowledge=0,
            total_time=20.0,
        )

    @pytest.fixture
    def broken_chain(self):
        """创建断链"""
        return ChainLink(
            patient_id="P003",
            patient_name="王五",
            test_item="血钾",
            critical_value="6.5",
            dept="急诊科",
            dept_code="DEPT002",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            status=ChainStatus.PENDING,
            severity=SeverityLevel.CRITICAL,
            total_time=60.0,
            notes="断链：自2026-03-30 10:00发出后无确认记录",
        )

    def test_detect_normal_chain_no_breakpoint(self, detector, normal_chain):
        """测试正常链路无断点"""
        breakpoints = detector.detect_breakpoints([normal_chain])
        assert len(breakpoints) == 0

    def test_detect_broken_chain(self, detector, broken_chain):
        """测试断链检测"""
        breakpoints = detector.detect_breakpoints([broken_chain])
        assert len(breakpoints) == 1
        bp = breakpoints[0]
        assert bp.breakpoint_type == BreakpointType.BROKEN_CHAIN
        assert bp.severity == SeverityLevel.CRITICAL
        assert bp.dept == "急诊科"

    def test_detect_timeout_chain(self, detector, timeout_chain):
        """测试超时链路检测"""
        breakpoints = detector.detect_breakpoints([timeout_chain])
        # 通知超时20分钟 > 5分钟阈值，应产生断点
        assert len(breakpoints) >= 1
        # 检查有通知超时断点
        notified_bps = [bp for bp in breakpoints if bp.breakpoint_type == BreakpointType.NOTIFIED_TIMEOUT]
        assert len(notified_bps) == 1
        assert notified_bps[0].overtime == 15.0  # 20 - 5 = 15

    def test_get_time_period_morning(self, detector):
        """测试上午时段判断"""
        morning_time = datetime(2026, 3, 30, 10, 0, 0)  # 周一上午10点
        period = detector._get_time_period(morning_time)
        assert period == TimePeriod.MORNING

    def test_get_time_period_afternoon(self, detector):
        """测试下午时段判断"""
        afternoon_time = datetime(2026, 3, 30, 14, 0, 0)  # 周一下午2点
        period = detector._get_time_period(afternoon_time)
        assert period == TimePeriod.AFTERNOON

    def test_get_time_period_night(self, detector):
        """测试夜班时段判断"""
        night_time = datetime(2026, 3, 30, 20, 0, 0)  # 周一晚上8点
        period = detector._get_time_period(night_time)
        assert period == TimePeriod.NIGHT

    def test_get_time_period_holiday(self, detector):
        """测试假日时段判断"""
        saturday_time = datetime(2026, 3, 28, 10, 0, 0)  # 周六
        period = detector._get_time_period(saturday_time)
        assert period == TimePeriod.HOLIDAY

    def test_calculate_severity_normal(self, detector):
        """测试严重等级计算 - 正常"""
        severity = detector._calculate_severity(5.0, 4.0)
        assert severity == SeverityLevel.NORMAL

    def test_calculate_severity_warning(self, detector):
        """测试严重等级计算 - 警告"""
        # 5 * 1.5 = 7.5, 8 < 7.5 不对... 让我重新理解
        # ratio = actual / expected = 8 / 5 = 1.6 >= 1.5 (WARNING_THRESHOLD)
        severity = detector._calculate_severity(5.0, 8.0)
        assert severity == SeverityLevel.WARNING

    def test_calculate_severity_serious(self, detector):
        """测试严重等级计算 - 严重"""
        # ratio = 11 / 5 = 2.2 >= 2.0 (SERIOUS_THRESHOLD)
        severity = detector._calculate_severity(5.0, 11.0)
        assert severity == SeverityLevel.SERIOUS

    def test_calculate_severity_critical(self, detector):
        """测试严重等级计算 - 危急"""
        # ratio = 16 / 5 = 3.2 >= 3.0 (CRITICAL_THRESHOLD)
        severity = detector._calculate_severity(5.0, 16.0)
        assert severity == SeverityLevel.CRITICAL

    def test_get_breakpoint_statistics(self, detector, broken_chain, timeout_chain):
        """测试断点统计"""
        breakpoints = detector.detect_breakpoints([broken_chain, timeout_chain])
        stats = detector.get_breakpoint_statistics(breakpoints)

        assert stats["total_breakpoints"] >= 2
        assert "BROKEN_CHAIN" in stats["by_type"]
        assert "CRITICAL" in stats["by_severity"]
        assert "心内科" in stats["by_dept"] or "急诊科" in stats["by_dept"]

    def test_filter_by_dept(self, detector, broken_chain, timeout_chain):
        """测试按科室过滤"""
        breakpoints = detector.detect_breakpoints([broken_chain, timeout_chain])
        dept_breakpoints = detector.filter_breakpoints_by_dept(breakpoints, "急诊科")
        assert len(dept_breakpoints) == 1
        assert dept_breakpoints[0].dept == "急诊科"

    def test_filter_by_severity(self, detector, broken_chain, timeout_chain):
        """测试按严重等级过滤"""
        breakpoints = detector.detect_breakpoints([broken_chain, timeout_chain])
        critical_breakpoints = detector.filter_breakpoints_by_severity(
            breakpoints, SeverityLevel.CRITICAL
        )
        assert len(critical_breakpoints) >= 1
        assert all(bp.severity == SeverityLevel.CRITICAL for bp in critical_breakpoints)


class TestDepartmentBreakpointDetector:
    """测试科室维度断点检测器"""

    def test_dept_specific_threshold(self):
        """测试科室特定阈值"""
        # ICU需要更快的响应速度
        dept_thresholds = {
            "ICU": {"notified": 2, "acknowledged": 5, "handled": 15},
            "心内科": {"notified": 5, "acknowledged": 15, "handled": 30},
        }

        detector = DepartmentBreakpointDetector(dept_thresholds=dept_thresholds)

        # 创建ICU链路（通知时间3分钟）
        icu_chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="ICU",
            dept_code="ICU",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            status=ChainStatus.NOTIFIED,
            severity=SeverityLevel.WARNING,
            time_to_notify=3.0,
            total_time=3.0,
        )

        breakpoints = detector.detect_breakpoints([icu_chain])
        # ICU阈值2分钟，3分钟超时，应有断点
        assert len(breakpoints) == 1
        assert breakpoints[0].breakpoint_type == BreakpointType.NOTIFIED_TIMEOUT


class TestTimePeriodBreakpointDetector:
    """测试时段维度断点检测器"""

    def test_period_specific_threshold(self):
        """测试时段特定阈值"""
        # 夜班响应可以更慢
        period_thresholds = {
            "NIGHT": {"notified": 10, "acknowledged": 30, "handled": 60},
            "MORNING": {"notified": 5, "acknowledged": 15, "handled": 30},
        }

        detector = TimePeriodBreakpointDetector(period_thresholds=period_thresholds)

        # 创建上午链路（通知时间8分钟）
        morning_chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),  # 上午10点
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 8, 0),
            status=ChainStatus.NOTIFIED,
            severity=SeverityLevel.WARNING,
            time_to_notify=8.0,
            total_time=8.0,
        )

        breakpoints = detector.detect_breakpoints([morning_chain])
        # 上午阈值5分钟，8分钟超时，应有断点
        assert len(breakpoints) == 1
        assert breakpoints[0].breakpoint_type == BreakpointType.NOTIFIED_TIMEOUT


class TestBreakpointWithConfig:
    """测试带配置的断点检测"""

    def test_custom_threshold_config(self):
        """测试自定义阈值配置"""
        config = ThresholdConfig(
            notified_threshold=3.0,
            acknowledged_threshold=10.0,
            handled_threshold=20.0,
        )

        detector = BreakpointDetector(threshold_config=config)

        # 创建链路（通知时间4分钟）
        chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 4, 0),
            status=ChainStatus.NOTIFIED,
            severity=SeverityLevel.WARNING,
            time_to_notify=4.0,
            total_time=4.0,
        )

        breakpoints = detector.detect_breakpoints([chain])
        # 阈值3分钟，实际4分钟，超时1分钟
        assert len(breakpoints) == 1
        assert breakpoints[0].breakpoint_type == BreakpointType.NOTIFIED_TIMEOUT
        assert breakpoints[0].overtime == 1.0

    def test_dept_override(self):
        """测试科室阈值覆盖"""
        dept_override = DeptThresholdOverride(
            dept_code="DEPT001",
            notified_threshold=2.0,
            acknowledged_threshold=5.0,
            handled_threshold=10.0,
        )

        detector = BreakpointDetector(dept_overrides=[dept_override])

        # 创建链路（通知时间3分钟）
        chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            status=ChainStatus.NOTIFIED,
            severity=SeverityLevel.WARNING,
            time_to_notify=3.0,
            total_time=3.0,
        )

        breakpoints = detector.detect_breakpoints([chain])
        # 科室阈值2分钟，实际3分钟，超时
        assert len(breakpoints) == 1
        assert breakpoints[0].breakpoint_type == BreakpointType.NOTIFIED_TIMEOUT

    def test_period_override(self):
        """测试时段阈值覆盖"""
        period_override = TimePeriodThresholdOverride(
            time_period=TimePeriod.NIGHT,
            notified_threshold=10.0,
            acknowledged_threshold=30.0,
            handled_threshold=60.0,
        )

        detector = BreakpointDetector(period_overrides=[period_override])

        # 创建夜班链路（通知时间8分钟）
        chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 22, 0, 0),  # 晚上10点
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 22, 8, 0),
            status=ChainStatus.NOTIFIED,
            severity=SeverityLevel.NORMAL,
            time_to_notify=8.0,
            total_time=8.0,
        )

        breakpoints = detector.detect_breakpoints([chain])
        # 夜班阈值10分钟，实际8分钟，不超时
        assert len(breakpoints) == 0


class TestComplexScenarios:
    """测试复杂场景"""

    def test_multiple_confirmations_with_timeouts(self):
        """测试多次确认但仍有超时"""
        detector = BreakpointDetector()

        # 创建链路（通知超时但总时长正常）
        chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 10, 0),
            status=ChainStatus.ACKNOWLEDGED,
            severity=SeverityLevel.WARNING,
            time_to_notify=10.0,        # 超时（>5分钟）
            time_to_acknowledge=5.0,   # 正常（<=15分钟）
            total_time=15.0,           # 正常
        )

        breakpoints = detector.detect_breakpoints([chain])
        # 只有通知超时
        assert len(breakpoints) == 1
        assert breakpoints[0].breakpoint_type == BreakpointType.NOTIFIED_TIMEOUT

    def test_total_timeout_but_individual_normal(self):
        """测试各环节正常但总时长超时"""
        detector = BreakpointDetector()

        # 创建链路（各环节正常但总时长超）
        chain = ChainLink(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            dept="心内科",
            dept_code="DEPT001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_operator="李技师",
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 25, 0),
            status=ChainStatus.HANDLED,
            severity=SeverityLevel.SERIOUS,
            time_to_notify=5.0,         # 刚好边界
            time_to_acknowledge=10.0,  # 正常
            time_to_handle=10.0,       # 正常
            total_time=25.0,           # 5+10+10=25 < 30 总时长边界
        )

        breakpoints = detector.detect_breakpoints([chain])
        # 不应有断点（都在阈值内）
        assert len(breakpoints) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
