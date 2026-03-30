"""
CLI 格式化器单元测试
测试链路表格、统计信息、告警信息的格式化输出
"""

import pytest
from datetime import datetime, timedelta
from io import StringIO
from rich.console import Console

from src.models import (
    ChainLink,
    ChainStatus,
    SeverityLevel,
)
from src.formatters.cli_formatter import (
    CLIFormatter,
    format_duration,
    format_timestamp,
)
from src.statistics import (
    OverallStatistics,
    DeptStatistics,
    TestItemStatistics,
    TimePeriodStatistics,
    TimePeriod,
)
from src.breakpoint_detector import (
    Breakpoint,
    BreakpointType,
)


class TestCLIFormatter:
    """CLI 格式化器测试"""

    @pytest.fixture
    def console(self):
        """创建测试用 Console"""
        return Console(file=StringIO(), force_terminal=True)

    @pytest.fixture
    def formatter(self, console):
        """创建测试用 CLIFormatter"""
        return CLIFormatter(verbose=False, console=console)

    @pytest.fixture
    def verbose_formatter(self, console):
        """创建详细模式的 CLIFormatter"""
        return CLIFormatter(verbose=True, console=console)

    @pytest.fixture
    def sample_chains(self):
        """创建测试用链路数据"""
        now = datetime.now()
        chains = [
            ChainLink(
                patient_id="P001",
                patient_name="张三",
                test_item="血钾",
                critical_value="6.5",
                dept="心内科",
                dept_code="DEPT001",
                report_time=now - timedelta(minutes=30),
                lab_operator="李检验",
                confirmer="王医生",
                confirmer_role="医生",
                confirm_time=now - timedelta(minutes=10),
                confirm_method="电话",
                status=ChainStatus.HANDLED,
                severity=SeverityLevel.NORMAL,
                total_time=20.0,
                time_to_notify=5.0,
                time_to_acknowledge=10.0,
                time_to_handle=5.0,
            ),
            ChainLink(
                patient_id="P002",
                patient_name="李四",
                test_item="血糖",
                critical_value="2.1",
                dept="急诊科",
                dept_code="DEPT002",
                report_time=now - timedelta(minutes=60),
                lab_operator="赵检验",
                status=ChainStatus.PENDING,
                severity=SeverityLevel.CRITICAL,
                total_time=60.0,
            ),
            ChainLink(
                patient_id="P003",
                patient_name="王五",
                test_item="血小板",
                critical_value="20",
                dept="ICU",
                dept_code="DEPT003",
                report_time=now - timedelta(minutes=45),
                lab_operator="孙检验",
                confirmer="周护士",
                confirmer_role="护士",
                confirm_time=now - timedelta(minutes=35),
                confirm_method="当面",
                status=ChainStatus.ACKNOWLEDGED,
                severity=SeverityLevel.WARNING,
                total_time=10.0,
                time_to_notify=5.0,
                time_to_acknowledge=5.0,
            ),
        ]
        return chains

    @pytest.fixture
    def sample_overall_stats(self):
        """创建测试用整体统计"""
        return OverallStatistics(
            total_count=100,
            confirmed_count=85,
            broken_count=15,
            confirmation_rate=0.85,
            avg_response_time=18.5,
            avg_time_to_notify=4.2,
            avg_time_to_acknowledge=8.3,
            avg_time_to_handle=6.0,
            timeout_count=12,
            timeout_rate=0.12,
            normal_count=70,
            warning_count=10,
            serious_count=5,
            critical_count=15,
            pending_count=5,
            notified_count=10,
            acknowledged_count=20,
            handled_count=65,
            unique_depts=5,
            unique_test_items=8,
        )

    @pytest.fixture
    def sample_dept_stats(self):
        """创建测试用科室统计"""
        return [
            DeptStatistics(
                dept="急诊科",
                dept_code="DEPT002",
                total_count=30,
                confirmed_count=20,
                broken_count=10,
                confirmation_rate=0.667,
                avg_response_time=25.0,
                timeout_count=8,
                timeout_rate=0.267,
            ),
            DeptStatistics(
                dept="心内科",
                dept_code="DEPT001",
                total_count=25,
                confirmed_count=24,
                broken_count=1,
                confirmation_rate=0.96,
                avg_response_time=10.0,
                timeout_count=1,
                timeout_rate=0.04,
            ),
        ]

    @pytest.fixture
    def sample_breakpoints(self, sample_chains):
        """创建测试用断点"""
        now = datetime.now()
        chain = sample_chains[1]  # 断链的链路
        return [
            Breakpoint(
                chain=chain,
                breakpoint_type=BreakpointType.BROKEN_CHAIN,
                expected_time=0,
                actual_time=60.0,
                overtime=60.0,
                severity=SeverityLevel.CRITICAL,
                dept=chain.dept,
                test_item=chain.test_item,
                report_time=chain.report_time,
                time_period=TimePeriod.MORNING,
            ),
        ]

    def test_formatter_init(self, formatter, console):
        """测试格式化器初始化"""
        assert formatter.verbose is False
        assert formatter.console is console

    def test_verbose_formatter_init(self, verbose_formatter):
        """测试详细模式格式化器初始化"""
        assert verbose_formatter.verbose is True

    def test_get_rate_color(self, formatter):
        """测试确认率颜色映射"""
        assert formatter._get_rate_color(0.96) == "green"
        assert formatter._get_rate_color(0.85) == "cyan"
        assert formatter._get_rate_color(0.70) == "yellow"
        assert formatter._get_rate_color(0.50) == "red"

    def test_print_header(self, formatter, console):
        """测试标题打印"""
        formatter.print_header("测试标题", "副标题")
        output = console.file.getvalue()
        assert "测试标题" in output
        assert "副标题" in output

    def test_print_chains_table(
        self, formatter, console, sample_chains
    ):
        """测试链路表格打印"""
        formatter.print_chains_table(sample_chains, max_rows=2)
        output = console.file.getvalue()
        assert "危急值链路详情" in output
        # 检查 truncated 的文本（控制台宽度限制）
        assert "心内" in output or "心内科" in output
        assert "急诊" in output or "急诊科" in output

    def test_print_chains_table_verbose(
        self, verbose_formatter, console, sample_chains
    ):
        """测试详细模式链路表格"""
        verbose_formatter.print_chains_table(sample_chains)
        output = console.file.getvalue()
        # verbose 模式下表头会被截断
        assert "确认" in output  # 确认人/确认方式/确认时间 都包含"确认"

    def test_print_chains_table_broken_only(
        self, formatter, console, sample_chains
    ):
        """测试只显示断链"""
        formatter.print_chains_table(sample_chains, show_broken_only=True)
        output = console.file.getvalue()
        # 断链是急诊科
        assert "急诊" in output or "急诊科" in output

    def test_print_overall_statistics(
        self, formatter, console, sample_overall_stats
    ):
        """测试整体统计打印"""
        formatter.print_overall_statistics(sample_overall_stats)
        output = console.file.getvalue()
        assert "总危急值数" in output
        assert "100" in output
        assert "85" in output

    def test_print_overall_statistics_verbose(
        self, verbose_formatter, console, sample_overall_stats
    ):
        """测试详细模式整体统计"""
        verbose_formatter.print_overall_statistics(sample_overall_stats)
        output = console.file.getvalue()
        assert "严重程度分布" in output
        assert "状态分布" in output

    def test_print_dept_statistics(
        self, formatter, console, sample_dept_stats
    ):
        """测试科室统计打印"""
        formatter.print_dept_statistics(sample_dept_stats)
        output = console.file.getvalue()
        assert "科室统计" in output
        assert "急诊科" in output
        assert "心内科" in output

    def test_print_alerts(self, formatter, console, sample_breakpoints):
        """测试告警打印"""
        formatter.print_alerts(sample_breakpoints)
        output = console.file.getvalue()
        assert "告警" in output
        assert "断链" in output

    def test_print_alerts_empty(self, formatter, console):
        """测试无告警情况"""
        formatter.print_alerts([])
        output = console.file.getvalue()
        assert "未发现超时告警" in output

    def test_print_success(self, formatter, console):
        """测试成功信息打印"""
        formatter.print_success("操作成功")
        output = console.file.getvalue()
        assert "✓" in output
        assert "操作成功" in output

    def test_print_error(self, formatter, console):
        """测试错误信息打印"""
        formatter.print_error("操作失败")
        output = console.file.getvalue()
        assert "✗" in output
        assert "操作失败" in output


class TestFormatHelpers:
    """格式化辅助函数测试"""

    def test_format_duration(self):
        """测试时长格式化"""
        assert format_duration(None) == "N/A"
        assert format_duration(30.0) == "30分钟"
        assert format_duration(90.0) == "1小时30分钟"
        assert format_duration(0.0) == "0分钟"

    def test_format_timestamp(self):
        """测试时间戳格式化"""
        dt = datetime(2024, 3, 15, 10, 30, 45)
        result = format_timestamp(dt)
        assert "2024-03-15" in result
        assert "10:30:45" in result
        assert format_timestamp(None) == "N/A"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
