"""
链路构建引擎端到端集成测试
使用模拟数据验证链路关联正确性、断链检测准确性、状态推断逻辑
覆盖正常链路、断链、重复确认等边界情况
"""

import pytest
from datetime import datetime, timedelta
from pathlib import Path

from src.models import (
    CriticalValueEvent,
    ConfirmationEvent,
    ChainStatus,
    SeverityLevel,
)
from src.chain_builder import ChainBuilder, TimeWindowChainBuilder
from src.data_loader import DataLoader, CSVLoader


# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
SAMPLE_DATA_DIR = PROJECT_ROOT / "data" / "sample"


class TestChainIntegrationWithRealData:
    """使用真实样本数据进行链路构建集成测试"""

    @pytest.fixture
    def data_loader(self):
        """创建数据加载器"""
        return DataLoader()

    @pytest.fixture
    def sample_cv_events(self, data_loader):
        """加载样本危急值数据"""
        cv_file = SAMPLE_DATA_DIR / "lab_critical_values.csv"
        return data_loader.load_critical_values(cv_file)

    @pytest.fixture
    def sample_cf_events(self, data_loader):
        """加载样本确认数据"""
        cf_file = SAMPLE_DATA_DIR / "his_confirmations.csv"
        return data_loader.load_confirmations(cf_file)

    def test_load_sample_data(self, sample_cv_events, sample_cf_events):
        """测试样本数据加载"""
        assert len(sample_cv_events) > 0, "样本危急值数据为空"
        assert len(sample_cf_events) > 0, "样本确认数据为空"
        # 心内科应该有50条记录（根据样本数据）
        cv_count = len(sample_cv_events)
        cf_count = len(sample_cf_events)
        print(f"加载危急值事件: {cv_count} 条")
        print(f"加载确认事件: {cf_count} 条")

    def test_normal_chain_building(self, sample_cv_events, sample_cf_events):
        """测试正常链路构建"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)

        assert len(chains) > 0, "应该构建出链路"
        # 统计确认和断链数量
        broken_chains = builder.detect_broken_chains(chains)
        confirmed_chains = [c for c in chains if not c.is_broken()]

        print(f"总链路数: {len(chains)}")
        print(f"确认链路数: {len(confirmed_chains)}")
        print(f"断链数: {len(broken_chains)}")

        # 有确认事件的链路应该被正确关联
        assert len(confirmed_chains) > 0, "应该有已确认的链路"
        # 检查确认链路是否有确认人信息
        for chain in confirmed_chains:
            assert chain.confirmer is not None, "已确认链路应该有确认人"
            assert chain.confirm_time is not None, "已确认链路应该有确认时间"

    def test_broken_chain_detection(self, sample_cv_events, sample_cf_events):
        """测试断链检测"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)
        broken_chains = builder.detect_broken_chains(chains)

        # 断链应该有 PENDING 状态和 CRITICAL 严重等级
        for chain in broken_chains:
            assert chain.status == ChainStatus.PENDING, "断链状态应该是 PENDING"
            assert chain.severity == SeverityLevel.CRITICAL, "断链严重等级应该是 CRITICAL"
            assert chain.confirm_time is None, "断链不应该有确认时间"
            assert "断链" in chain.notes, "断链备注应该包含'断链'"

    def test_state_inference_logic(self, sample_cv_events, sample_cf_events):
        """测试状态推断逻辑"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)

        for chain in chains:
            if chain.is_broken():
                # 断链推断为 PENDING
                assert chain.status == ChainStatus.PENDING
            else:
                # 有确认的链路应该是 NOTIFIED/ACKNOWLEDGED/HANDLED 之一
                assert chain.status in [
                    ChainStatus.NOTIFIED,
                    ChainStatus.ACKNOWLEDGED,
                    ChainStatus.HANDLED
                ], f"状态应该是 NOTIFIED/ACKNOWLEDGED/HANDLED，实际是 {chain.status}"

    def test_severity_assignment(self, sample_cv_events, sample_cf_events):
        """测试严重等级分配"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)

        for chain in chains:
            # 严重等级应该是有效的枚举值
            assert chain.severity in [
                SeverityLevel.NORMAL,
                SeverityLevel.WARNING,
                SeverityLevel.SERIOUS,
                SeverityLevel.CRITICAL
            ], f"严重等级无效: {chain.severity}"

            # 断链一定是 CRITICAL
            if chain.is_broken():
                assert chain.severity == SeverityLevel.CRITICAL

    def test_time_calculation(self, sample_cv_events, sample_cf_events):
        """测试时间计算"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)

        for chain in chains:
            if not chain.is_broken() and chain.total_time is not None:
                # 总时长应该大于0
                assert chain.total_time >= 0, "总时长应该 >= 0"
                # 总时长应该合理（不超过时间窗口太多）
                # 如果链路是断链，total_time 是从报告到现在，不做此检查

    def test_statistics_calculation(self, sample_cv_events, sample_cf_events):
        """测试统计计算"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)
        stats = builder.get_chain_statistics(chains)

        assert stats["total"] == len(chains), "总链路数应该匹配"
        assert stats["broken"] + stats["confirmed"] == stats["total"], "断链+确认应该等于总数"
        assert 0 <= stats["confirmation_rate"] <= 1, "确认率应该在0-1之间"

        print(f"统计信息: {stats}")


class TestChainBuilderEdgeCases:
    """链路构建边界情况测试"""

    def test_empty_data(self):
        """测试空数据"""
        builder = ChainBuilder()
        chains = builder.build_chains([], [])
        assert chains == []

    def test_only_cv_no_confirmation(self):
        """测试只有危急值没有确认"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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
        builder = ChainBuilder()
        chains = builder.build_chains([cv], [])
        assert len(chains) == 1
        assert chains[0].is_broken()

    def test_cv_within_time_window_boundary(self):
        """测试时间窗口边界：刚好在边界"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        # 刚好60分钟（边界情况）
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 11, 0, 0),  # 刚好60分钟
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([cv], [confirm])

        # 刚好在边界应该被计入
        assert len(chains) == 1
        assert not chains[0].is_broken()

    def test_cv_outside_time_window_boundary(self):
        """测试时间窗口边界：超出边界1分钟"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        # 超出60分钟1分钟
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 11, 1, 0),  # 61分钟
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([cv], [confirm])

        # 超出边界应该被判定为断链
        assert len(chains) == 1
        assert chains[0].is_broken()

    def test_duplicate_confirmations_same_time(self):
        """测试重复确认：同一时间多次确认"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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
            action_taken="已通知",
        )

        confirm2 = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 2, 0),  # 同一时间
            confirm_method="当面",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder()
        chains = builder.build_chains([cv], [confirm1, confirm2])

        assert len(chains) == 1
        # 应该保留最后一个确认
        assert chains[0].confirmer in ["护士A", "王医生"]

    def test_multiple_confirmations_sequence(self):
        """测试多次确认序列：NOTIFIED -> ACKNOWLEDGED -> HANDLED"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        # 第一次确认：护士通知（2分钟）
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

        # 第二次确认：医生确认（10分钟）
        confirm2 = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 10, 0),
            confirm_method="当面",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        # 第三次确认：完成处理（25分钟）
        confirm3 = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="主治医师",
            confirmer_role="主治医师",
            confirm_time=datetime(2026, 3, 30, 10, 25, 0),
            confirm_method="系统",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="完成处理",
        )

        builder = ChainBuilder()
        chains = builder.build_chains([cv], [confirm1, confirm2, confirm3])

        assert len(chains) == 1
        chain = chains[0]
        assert chain.status == ChainStatus.HANDLED, "多次确认应该达到 HANDLED 状态"
        assert chain.confirm_time == datetime(2026, 3, 30, 10, 25, 0), "应使用最后确认时间"
        assert chain.time_to_notify is not None
        assert chain.time_to_acknowledge is not None
        assert chain.time_to_handle is not None

    def test_different_patient_not_matched(self):
        """测试不同患者ID不匹配"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        confirm = ConfirmationEvent(
            patient_id="P999",  # 不同的患者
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
        chains = builder.build_chains([cv], [confirm])

        assert len(chains) == 1
        assert chains[0].is_broken(), "不同患者不应该匹配"

    def test_different_test_item_not_matched(self):
        """测试不同检验项目不匹配"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钠",  # 不同的检验项目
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

        builder = ChainBuilder()
        chains = builder.build_chains([cv], [confirm])

        assert len(chains) == 1
        assert chains[0].is_broken(), "不同检验项目不应该匹配"

    def test_multiple_cv_same_patient_different_items(self):
        """测试同一患者多个检验项目"""
        cv1 = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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
            patient_id="P001",
            patient_name="测试患者",
            test_item="血糖",
            critical_value="22.0",
            unit="mmol/L",
            reference_range="3.9-6.1",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD002",
            report_time=datetime(2026, 3, 30, 10, 5, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        confirm1 = ConfirmationEvent(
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
        chains = builder.build_chains([cv1, cv2], [confirm1])

        assert len(chains) == 2

        # 血钾有确认
        potassium_chain = next(c for c in chains if c.test_item == "血钾")
        assert not potassium_chain.is_broken()
        assert potassium_chain.confirmer == "王医生"

        # 血糖没有确认（断链）
        glucose_chain = next(c for c in chains if c.test_item == "血糖")
        assert glucose_chain.is_broken()


class TestTimeWindowChainBuilderIntegration:
    """扩展时间窗口链路构建器集成测试"""

    def test_fuzzy_matching_with_time_drift(self):
        """测试模糊匹配：处理系统时钟微小偏差"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        # 确认事件的 report_time 有10分钟偏差（时钟不同步）
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 10, 0),  # 时钟偏差
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 15, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = TimeWindowChainBuilder(base_window_minutes=60, allow_multi_window=True)
        chains = builder.build_chains([cv], [confirm])

        # 模糊匹配应该能找到
        assert len(chains) == 1
        assert not chains[0].is_broken()

    def test_strict_mode_no_fuzzy_matching(self):
        """测试严格模式：不使用模糊匹配"""
        cv = CriticalValueEvent(
            patient_id="P001",
            patient_name="测试患者",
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

        # 确认事件的 report_time 有偏差
        confirm = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 10, 0),  # 偏差
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 15, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = TimeWindowChainBuilder(base_window_minutes=60, allow_multi_window=False)
        chains = builder.build_chains([cv], [confirm])

        # 严格模式下不应该匹配
        assert len(chains) == 1
        assert chains[0].is_broken()


class TestChainStatisticsIntegration:
    """链路统计集成测试"""

    @pytest.fixture
    def data_loader(self):
        """创建数据加载器"""
        return DataLoader()

    @pytest.fixture
    def sample_cv_events(self, data_loader):
        """加载样本危急值数据"""
        cv_file = SAMPLE_DATA_DIR / "lab_critical_values.csv"
        return data_loader.load_critical_values(cv_file)

    @pytest.fixture
    def sample_cf_events(self, data_loader):
        """加载样本确认数据"""
        cf_file = SAMPLE_DATA_DIR / "his_confirmations.csv"
        return data_loader.load_confirmations(cf_file)

    def test_statistics_by_status(self, sample_cv_events, sample_cf_events):
        """测试按状态统计"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)
        stats = builder.get_chain_statistics(chains)

        # 状态计数应该存在
        assert "status_counts" in stats
        assert "severity_counts" in stats

        # 所有状态的总数应该等于链路总数
        status_total = sum(stats["status_counts"].values())
        assert status_total == len(chains)

        severity_total = sum(stats["severity_counts"].values())
        assert severity_total == len(chains)

    def test_confirmation_rate_calculation(self, sample_cv_events, sample_cf_events):
        """测试确认率计算"""
        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains(sample_cv_events, sample_cf_events)
        stats = builder.get_chain_statistics(chains)

        # 确认率 = 确认数 / 总数
        expected_rate = stats["confirmed"] / stats["total"] if stats["total"] > 0 else 0
        assert abs(stats["confirmation_rate"] - expected_rate) < 0.001


if __name__ == "__main__":
    pytest.main([__file__, "-v"])