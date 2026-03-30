"""
导出器模块单元测试
测试CSV和Excel导出功能
"""

import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.models import ChainLink, ChainStatus, SeverityLevel
from src.exporters.csv_exporter import CSVExporter
from src.exporters.excel_exporter import ExcelExporter


@pytest.fixture
def sample_chains():
    """创建示例链路数据"""
    base_time = datetime(2024, 1, 15, 10, 0, 0)

    chains = []

    # 正常链路
    chains.append(ChainLink(
        patient_id="P001",
        patient_name="张三",
        test_item="血钾",
        critical_value="6.5",
        dept="心内科",
        dept_code="DEPT001",
        report_time=base_time,
        lab_operator="李检验",
        confirmer="王医生",
        confirmer_role="医生",
        confirm_time=base_time + timedelta(minutes=10),
        confirm_method="电话",
        action_taken="已处理",
        status=ChainStatus.ACKNOWLEDGED,
        severity=SeverityLevel.NORMAL,
        time_to_notify=3.0,
        time_to_acknowledge=7.0,
        total_time=10.0,
        order_no="ORD001",
        lab_code="LAB001",
    ))

    # 断链
    chains.append(ChainLink(
        patient_id="P002",
        patient_name="李四",
        test_item="血糖",
        critical_value="2.1",
        dept="急诊科",
        dept_code="DEPT002",
        report_time=base_time + timedelta(hours=1),
        lab_operator="赵检验",
        status=ChainStatus.PENDING,
        severity=SeverityLevel.SERIOUS,
        order_no="ORD002",
    ))

    # 超时链路
    chains.append(ChainLink(
        patient_id="P003",
        patient_name="王五",
        test_item="血钠",
        critical_value="118",
        dept="ICU",
        dept_code="DEPT003",
        report_time=base_time + timedelta(hours=2),
        lab_operator="孙检验",
        confirmer="周医生",
        confirmer_role="医生",
        confirm_time=base_time + timedelta(hours=2, minutes=45),
        confirm_method="当面",
        action_taken="补液处理",
        status=ChainStatus.HANDLED,
        severity=SeverityLevel.WARNING,
        time_to_notify=5.0,
        time_to_acknowledge=40.0,
        total_time=45.0,
        order_no="ORD003",
    ))

    return chains


class TestCSVExporter:
    """CSV导出器测试"""

    def test_export_chains_basic(self, sample_chains, tmp_path):
        """测试基本导出功能"""
        exporter = CSVExporter()
        output_file = tmp_path / "chains.csv"

        result = exporter.export_chains(sample_chains, str(output_file))

        assert Path(result).exists()
        assert output_file.stat().st_size > 0

    def test_export_chains_content(self, sample_chains, tmp_path):
        """测试导出内容正确性"""
        exporter = CSVExporter()
        output_file = tmp_path / "chains.csv"

        exporter.export_chains(sample_chains, str(output_file))

        # 读取并验证内容
        with open(output_file, "r", encoding="utf-8-sig") as f:
            content = f.read()

        # 验证包含关键字段
        assert "患者ID" in content
        assert "科室" in content
        assert "检验项目" in content
        assert "P001" in content
        assert "P002" in content
        assert "心内科" in content
        assert "急诊科" in content

    def test_export_chains_excludes_broken(self, sample_chains, tmp_path):
        """测试排除断链功能"""
        exporter = CSVExporter()
        output_file = tmp_path / "chains_no_break.csv"

        exporter.export_chains(sample_chains, str(output_file), include_break_chains=False)

        with open(output_file, "r", encoding="utf-8-sig") as f:
            content = f.read()

        # P002是断链，不应包含
        assert "P002" not in content
        # P001和P003是正常链路，应包含
        assert "P001" in content
        assert "P003" in content

    def test_export_break_chains_only(self, sample_chains, tmp_path):
        """测试仅导出断链"""
        exporter = CSVExporter()
        output_file = tmp_path / "broken_chains.csv"

        exporter.export_break_chains_only(sample_chains, str(output_file))

        with open(output_file, "r", encoding="utf-8-sig") as f:
            content = f.read()

        # 只有P002是断链
        assert "P002" in content
        assert "P001" not in content
        assert "P003" not in content

    def test_export_summary_csv(self, sample_chains, tmp_path):
        """测试汇总CSV导出"""
        exporter = CSVExporter()
        output_file = tmp_path / "summary.csv"

        exporter.export_summary_csv(sample_chains, str(output_file))

        assert output_file.exists()

        with open(output_file, "r", encoding="utf-8-sig") as f:
            content = f.read()

        assert "总危急值数" in content
        assert "3" in content

    def test_export_empty_chains(self, tmp_path):
        """测试空数据导出"""
        exporter = CSVExporter()
        output_file = tmp_path / "empty.csv"

        result = exporter.export_chains([], str(output_file))

        # 空数据会创建仅有表头的CSV文件
        assert Path(result).exists()
        with open(output_file, "r", encoding="utf-8-sig") as f:
            content = f.read()
        # CSV应只有表头
        assert "患者ID" in content


class TestExcelExporter:
    """Excel导出器测试"""

    def test_export_statistics_basic(self, sample_chains, tmp_path):
        """测试基本导出功能"""
        from src.statistics import StatisticsAnalyzer

        exporter = ExcelExporter()
        output_file = tmp_path / "report.xlsx"

        analyzer = StatisticsAnalyzer()
        overall = analyzer.analyze(sample_chains)
        dept_stats = analyzer.analyze_by_dept(sample_chains)
        item_stats = analyzer.analyze_by_test_item(sample_chains)
        period_stats = analyzer.analyze_by_time_period(sample_chains)
        weekday_stats = analyzer.analyze_by_weekday(sample_chains)

        result = exporter.export_statistics(
            output_path=str(output_file),
            overall_stats=overall,
            dept_stats=dept_stats,
            item_stats=item_stats,
            period_stats=period_stats,
            weekday_stats=weekday_stats,
            breakpoints=[],
        )

        assert Path(result).exists()
        assert output_file.stat().st_size > 0

    def test_export_with_multiple_sheets(self, sample_chains, tmp_path):
        """测试多Sheet导出"""
        from src.statistics import StatisticsAnalyzer

        exporter = ExcelExporter()
        output_file = tmp_path / "report_multi.xlsx"

        analyzer = StatisticsAnalyzer()
        overall = analyzer.analyze(sample_chains)
        dept_stats = analyzer.analyze_by_dept(sample_chains)
        item_stats = analyzer.analyze_by_test_item(sample_chains)
        period_stats = analyzer.analyze_by_time_period(sample_chains)
        weekday_stats = analyzer.analyze_by_weekday(sample_chains)

        exporter.export_statistics(
            output_path=str(output_file),
            overall_stats=overall,
            dept_stats=dept_stats,
            item_stats=item_stats,
            period_stats=period_stats,
            weekday_stats=weekday_stats,
            breakpoints=[],
        )

        # 读取Excel验证Sheet数量
        import pandas as pd
        xl = pd.ExcelFile(output_file)

        expected_sheets = ["整体概览", "科室统计", "检验项目统计", "时段统计", "星期统计", "断点明细"]
        for sheet in expected_sheets:
            assert sheet in xl.sheet_names

    def test_export_empty_statistics(self, tmp_path):
        """测试空统计数据导出"""
        exporter = ExcelExporter()
        output_file = tmp_path / "empty_report.xlsx"

        result = exporter.export_statistics(
            output_path=str(output_file),
            overall_stats=None,
            dept_stats=None,
            item_stats=None,
            period_stats=None,
            weekday_stats=None,
            breakpoints=None,
        )

        assert Path(result).exists()
