"""
链路构建引擎单元测试
"""

import pytest
from datetime import datetime, timedelta

from src.models import (
    CriticalValueEvent,
    ConfirmationEvent,
    ChainLink,
    ChainStatus,
    SeverityLevel,
)
from src.chain_builder import ChainBuilder, TimeWindowChainBuilder, ChainBuilderError


class TestChainBuilder:
    """测试基础链路构建器"""

    @pytest.fixture
    def sample_cv_event(self):
        """创建示例危急值事件"""
        return CriticalValueEvent(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

    @pytest.fixture
    def sample_cf_event(self):
        """创建示例确认事件"""
        return ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

    def test_build_chain_with_confirmation(self, sample_cv_event, sample_cf_event):
        """测试有确认事件的链路构建"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [sample_cf_event])

        assert len(chains) == 1
        chain = chains[0]
        assert chain.patient_id == "P001"
        assert chain.test_item == "血钾"
        assert chain.confirmer == "王医生"
        assert chain.confirm_time == datetime(2026, 3, 30, 10, 3, 0)
        assert chain.status in [ChainStatus.NOTIFIED, ChainStatus.ACKNOWLEDGED, ChainStatus.HANDLED]

    def test_build_chain_broken_chain(self, sample_cv_event):
        """测试断链检测（无确认事件）"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [])

        assert len(chains) == 1
        chain = chains[0]
        assert chain.is_broken()
        assert chain.status == ChainStatus.PENDING
        assert chain.severity == SeverityLevel.CRITICAL
        assert "断链" in chain.notes

    def test_time_window_filter(self, sample_cv_event, sample_cf_event):
        """测试时间窗口过滤"""
        # 确认时间超过时间窗口
        late_confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 12, 0, 0),  # 2小时后，超过60分钟窗口
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [late_confirm])

        # 确认事件因超出时间窗口被过滤，链路应为断链
        assert len(chains) == 1
        chain = chains[0]
        assert chain.is_broken()

    def test_multiple_confirmations(self, sample_cv_event):
        """测试多次确认"""
        confirm1 = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="护士A",
            confirmer_role="护士",
            confirm_time=datetime(2026, 3, 30, 10, 2, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已通知医生",
        )

        confirm2 = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 5, 0),
            confirm_method="当面",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="开医嘱",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm1, confirm2])

        assert len(chains) == 1
        chain = chains[0]
        # 使用最后一次确认
        assert chain.confirmer == "王医生"
        assert chain.confirm_time == datetime(2026, 3, 30, 10, 5, 0)
        assert "2次确认记录" in chain.notes

    def test_different_patient_no_match(self, sample_cv_event):
        """测试不同患者不匹配"""
        confirm = ConfirmationEvent(
            patient_id="P002",  # 不同患者
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm])

        assert len(chains) == 1
        chain = chains[0]
        assert chain.is_broken()

    def test_different_test_item_no_match(self, sample_cv_event):
        """测试不同检验项目不匹配"""
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钠",  # 不同检验项目
            critical_value="160",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm])

        assert len(chains) == 1
        chain = chains[0]
        assert chain.is_broken()

    def test_empty_critical_values(self):
        """测试空危急值列表"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([], [])

        assert chains == []

    def test_severity_determination_fast(self, sample_cv_event):
        """测试严重等级判断 - 快速响应"""
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 2, 0),  # 2分钟内
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm])

        chain = chains[0]
        assert chain.severity == SeverityLevel.NORMAL

    def test_severity_determination_warning(self, sample_cv_event):
        """测试严重等级判断 - 警告级别"""
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 10, 0),  # 10分钟
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm])

        chain = chains[0]
        assert chain.severity == SeverityLevel.WARNING

    def test_severity_determination_serious(self, sample_cv_event):
        """测试严重等级判断 - 严重级别"""
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 20, 0),  # 20分钟
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm])

        chain = chains[0]
        assert chain.severity == SeverityLevel.SERIOUS

    def test_severity_determination_critical(self, sample_cv_event):
        """测试严重等级判断 - 危急级别"""
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 45, 0),  # 45分钟
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([sample_cv_event], [confirm])

        chain = chains[0]
        assert chain.severity == SeverityLevel.CRITICAL


class TestTimeWindowChainBuilder:
    """测试扩展时间窗口链路构建器"""

    def test_multi_window_matching(self):
        """测试多时间窗口匹配（处理时钟微小差异）"""
        cv_event = CriticalValueEvent(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        # 确认事件的report_time略有偏差（晚12分钟，时钟差异场景）
        # 基础窗口是60分钟，但多窗口偏移是15分钟，应该能匹配
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 12, 0),  # 晚12分钟（系统时钟差异）
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 15, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = TimeWindowChainBuilder(base_window_minutes=60, allow_multi_window=True)
        chains = builder.build_chains([cv_event], [confirm])

        # 多窗口模式下应该能匹配到
        assert len(chains) == 1
        chain = chains[0]
        assert not chain.is_broken()
        assert chain.confirm_time == datetime(2026, 3, 30, 10, 15, 0)


class TestChainStatistics:
    """测试链路统计"""

    def test_statistics_calculation(self):
        """测试统计计算"""
        cv1 = CriticalValueEvent(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        cv2 = CriticalValueEvent(
            patient_id="P002",
            patient_name="李四",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD002",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder()
        chains = builder.build_chains([cv1, cv2], [confirm])

        stats = builder.get_chain_statistics(chains)

        assert stats["total"] == 2
        assert stats["broken"] == 1
        assert stats["confirmed"] == 1
        assert stats["confirmation_rate"] == 0.5


class TestBrokenChainDetection:
    """测试断链检测"""

    def test_detect_broken_chains(self):
        """测试断链检测"""
        cv1 = CriticalValueEvent(
            patient_id="P001",
            patient_name="张三",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD001",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        cv2 = CriticalValueEvent(
            patient_id="P002",
            patient_name="李四",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD002",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 3, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder()
        chains = builder.build_chains([cv1, cv2], [confirm])
        broken = builder.detect_broken_chains(chains)

        assert len(broken) == 1
        assert broken[0].patient_id == "P002"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
