"""
统计分析模块单元测试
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
from src.chain_builder import ChainBuilder
from src.statistics import (
    StatisticsAnalyzer,
    DeptStatistics,
    TestItemStatistics,
    TimePeriodStatistics,
    WeekdayStatistics,
    OverallStatistics,
    ComparisonData,
    TimePeriod,
)


class TestStatisticsAnalyzer:
    """测试统计分析器"""

    @pytest.fixture
    def analyzer(self):
        return StatisticsAnalyzer(timeout_threshold=30.0)

    @pytest.fixture
    def sample_chains(self):
        """创建示例链路数据"""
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
            report_time=datetime(2026, 3, 30, 14, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        cv3 = CriticalValueEvent(
            patient_id="P003",
            patient_name="王五",
            test_item="血糖",
            critical_value="2.1",
            unit="mmol/L",
            reference_range="3.9-6.1",
            dept="急诊科",
            dept_code="DEPT002",
            specimen_type="血液",
            order_no="ORD003",
            report_time=datetime(2026, 3, 30, 9, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )

        # cv1: 正常确认（2分钟）
        cf1 = ConfirmationEvent(
            patient_id="P001",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 2, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        # cv2: 超时确认（40分钟）
        cf2 = ConfirmationEvent(
            patient_id="P002",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 30, 14, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 14, 40, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([cv1, cv2, cv3], [cf1, cf2])
        return chains

    def test_analyze_empty_chains(self, analyzer):
        """测试空链路列表"""
        stats = analyzer.analyze([])
        assert stats.total_count == 0
        assert stats.confirmed_count == 0
        assert stats.broken_count == 0
        assert stats.confirmation_rate == 0.0

    def test_analyze_overall(self, analyzer, sample_chains):
        """测试整体统计"""
        stats = analyzer.analyze(sample_chains)

        assert stats.total_count == 3
        assert stats.broken_count == 1  # P003断链
        assert stats.confirmed_count == 2
        assert abs(stats.confirmation_rate - 2/3) < 0.01
        assert stats.timeout_count == 1  # P002超时（40分钟>30分钟）
        assert stats.unique_depts == 2
        assert stats.unique_test_items == 2

    def test_analyze_by_dept(self, analyzer, sample_chains):
        """测试科室统计"""
        dept_stats = analyzer.analyze_by_dept(sample_chains)

        assert len(dept_stats) == 2

        # 心内科：2条，1条断链（P002无cf但实际...不对，P002有cf但超时）
        # 重新看：cv1和cv2都是心内科，cv1正常，cv2超时，P003是急诊科断链
        xinao = next((d for d in dept_stats if d.dept == "心内科"), None)
        assert xinao is not None
        assert xinao.total_count == 2
        assert xinao.confirmed_count == 2
        assert xinao.broken_count == 0
        assert xinao.timeout_count == 1  # P002超时

        jizhen = next((d for d in dept_stats if d.dept == "急诊科"), None)
        assert jizhen is not None
        assert jizhen.total_count == 1
        assert jizhen.confirmed_count == 0
        assert jizhen.broken_count == 1

    def test_analyze_by_test_item(self, analyzer, sample_chains):
        """测试检验项目统计"""
        item_stats = analyzer.analyze_by_test_item(sample_chains)

        assert len(item_stats) == 2

        xuejia = next((i for i in item_stats if i.test_item == "血钾"), None)
        assert xuejia is not None
        assert xuejia.total_count == 2
        assert xuejia.confirmed_count == 2
        assert xuejia.timeout_count == 1

        xuetang = next((i for i in item_stats if i.test_item == "血糖"), None)
        assert xuetang is not None
        assert xuetang.total_count == 1
        assert xuetang.confirmed_count == 0
        assert xuetang.broken_count == 1

    def test_analyze_by_time_period(self, analyzer):
        """测试时段统计"""
        # 构造不同时段的链路
        chains = []

        # 上午时段 (10:00)
        cv1 = CriticalValueEvent(
            patient_id="P001", patient_name="张三", test_item="血钾",
            critical_value="6.5", unit="mmol/L", reference_range="3.5-5.3",
            dept="心内科", dept_code="DEPT001", specimen_type="血液",
            order_no="ORD001", report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001", lab_operator="李技师",
        )
        cf1 = ConfirmationEvent(
            patient_id="P001", test_item="血钾", critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生", confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 5, 0),
            confirm_method="电话", dept="心内科", dept_code="DEPT001",
            action_taken="已处理",
        )

        # 下午时段 (14:00)
        cv2 = CriticalValueEvent(
            patient_id="P002", patient_name="李四", test_item="血钾",
            critical_value="6.5", unit="mmol/L", reference_range="3.5-5.3",
            dept="心内科", dept_code="DEPT001", specimen_type="血液",
            order_no="ORD002", report_time=datetime(2026, 3, 30, 14, 0, 0),
            lab_code="LAB001", lab_operator="李技师",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([cv1, cv2], [cf1])

        period_stats = analyzer.analyze_by_time_period(chains)

        morning = next((p for p in period_stats if p.time_period == TimePeriod.MORNING), None)
        assert morning is not None
        assert morning.total_count == 1

        afternoon = next((p for p in period_stats if p.time_period == TimePeriod.AFTERNOON), None)
        assert afternoon is not None
        assert afternoon.total_count == 1

    def test_analyze_by_weekday(self, analyzer, sample_chains):
        """测试星期统计"""
        weekday_stats = analyzer.analyze_by_weekday(sample_chains)

        assert len(weekday_stats) == 7

        # 2026-03-30 是星期一
        monday = next((w for w in weekday_stats if w.weekday == "星期一"), None)
        assert monday is not None
        assert monday.total_count == 3

        # 其他日期为0
        for wd in weekday_stats:
            if wd.weekday != "星期一":
                assert wd.total_count == 0

    def test_comparison_data(self, analyzer, sample_chains):
        """测试同比环比计算"""
        # 本期数据
        current = sample_chains

        # 上期数据（只有一个确认）
        cv_prev = CriticalValueEvent(
            patient_id="P100",
            patient_name="测试",
            test_item="血钾",
            critical_value="6.5",
            unit="mmol/L",
            reference_range="3.5-5.3",
            dept="心内科",
            dept_code="DEPT001",
            specimen_type="血液",
            order_no="ORD100",
            report_time=datetime(2026, 3, 23, 10, 0, 0),
            lab_code="LAB001",
            lab_operator="李技师",
        )
        cf_prev = ConfirmationEvent(
            patient_id="P100",
            test_item="血钾",
            critical_value="6.5",
            report_time=datetime(2026, 3, 23, 10, 0, 0),
            confirmer="王医生",
            confirmer_role="医生",
            confirm_time=datetime(2026, 3, 23, 10, 2, 0),
            confirm_method="电话",
            dept="心内科",
            dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        previous = builder.build_chains([cv_prev], [cf_prev])

        comparison = analyzer.calc_comparison(current, previous, "confirmation_rate")

        assert isinstance(comparison, ComparisonData)
        assert comparison.trend in ["up", "down", "stable"]
        # 本期确认率 2/3，上期确认率 1/1=1.0，本期应该下降
        assert comparison.current_value < comparison.previous_value

    def test_generate_summary_table(self, analyzer, sample_chains):
        """测试汇总表格生成"""
        table = analyzer.generate_summary_table(sample_chains)

        assert isinstance(table, list)
        assert len(table) > 0

        # 检查表头存在
        headers = table[1]
        assert "指标" in headers
        assert "数值" in headers

    def test_avg_response_time_calculation(self, analyzer):
        """测试平均响应时长计算"""
        cv1 = CriticalValueEvent(
            patient_id="P001", patient_name="张三", test_item="血钾",
            critical_value="6.5", unit="mmol/L", reference_range="3.5-5.3",
            dept="心内科", dept_code="DEPT001", specimen_type="血液",
            order_no="ORD001", report_time=datetime(2026, 3, 30, 10, 0, 0),
            lab_code="LAB001", lab_operator="李技师",
        )
        cv2 = CriticalValueEvent(
            patient_id="P002", patient_name="李四", test_item="血钾",
            critical_value="6.5", unit="mmol/L", reference_range="3.5-5.3",
            dept="心内科", dept_code="DEPT001", specimen_type="血液",
            order_no="ORD002", report_time=datetime(2026, 3, 30, 11, 0, 0),
            lab_code="LAB001", lab_operator="李技师",
        )

        # 确认时间分别为2分钟和5分钟
        cf1 = ConfirmationEvent(
            patient_id="P001", test_item="血钾", critical_value="6.5",
            report_time=datetime(2026, 3, 30, 10, 0, 0),
            confirmer="王医生", confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 10, 2, 0),
            confirm_method="电话", dept="心内科", dept_code="DEPT001",
            action_taken="已处理",
        )
        cf2 = ConfirmationEvent(
            patient_id="P002", test_item="血钾", critical_value="6.5",
            report_time=datetime(2026, 3, 30, 11, 0, 0),
            confirmer="王医生", confirmer_role="医生",
            confirm_time=datetime(2026, 3, 30, 11, 5, 0),
            confirm_method="电话", dept="心内科", dept_code="DEPT001",
            action_taken="已处理",
        )

        builder = ChainBuilder(time_window_minutes=60)
        chains = builder.build_chains([cv1, cv2], [cf1, cf2])

        stats = analyzer.analyze(chains)

        # 平均响应时长应为 (2+5)/2 = 3.5 分钟
        assert stats.avg_response_time is not None
        assert abs(stats.avg_response_time - 3.5) < 0.1

    def test_severity_distribution(self, analyzer, sample_chains):
        """测试严重等级分布"""
        stats = analyzer.analyze(sample_chains)

        # P001: 2分钟 -> NORMAL
        # P002: 40分钟 -> CRITICAL
        # P003: 断链 -> CRITICAL
        assert stats.normal_count >= 1
        assert stats.critical_count >= 2

    def test_status_distribution(self, analyzer, sample_chains):
        """测试状态分布"""
        stats = analyzer.analyze(sample_chains)

        # P001: NOTIFIED/ACKNOWLEDGED
        # P002: HANDLED
        # P003: PENDING(断链)
        assert stats.pending_count >= 1
        assert stats.notified_count + stats.acknowledged_count + stats.handled_count >= 2


class TestDeptStatistics:
    """测试科室统计类"""

    def test_to_dict(self):
        """测试字典转换"""
        stats = DeptStatistics(
            dept="心内科",
            dept_code="DEPT001",
            total_count=10,
            confirmed_count=8,
            broken_count=2,
            confirmation_rate=0.8,
            avg_response_time=5.5,
            timeout_count=1,
            timeout_rate=0.1,
        )

        d = stats.to_dict()
        assert d["dept"] == "心内科"
        assert d["total_count"] == 10
        assert d["confirmation_rate"] == 0.8


class TestTimePeriodStatistics:
    """测试时段统计类"""

    def test_to_dict(self):
        """测试字典转换"""
        stats = TimePeriodStatistics(
            time_period=TimePeriod.MORNING,
            period_name="上午 (8:00-12:00)",
            total_count=5,
            confirmed_count=4,
            broken_count=1,
            confirmation_rate=0.8,
        )

        d = stats.to_dict()
        assert d["time_period"] == "MORNING"
        assert d["period_name"] == "上午 (8:00-12:00)"
        assert d["total_count"] == 5


class TestOverallStatistics:
    """测试整体统计类"""

    def test_to_dict(self):
        """测试字典转换"""
        stats = OverallStatistics(
            total_count=100,
            confirmed_count=80,
            broken_count=20,
            confirmation_rate=0.8,
            avg_response_time=10.5,
            timeout_count=5,
            timeout_rate=0.05,
            unique_depts=5,
            unique_test_items=10,
        )

        d = stats.to_dict()
        assert d["total_count"] == 100
        assert d["confirmed_count"] == 80
        assert d["confirmation_rate"] == 0.8
        assert d["unique_depts"] == 5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
