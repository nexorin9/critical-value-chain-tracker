#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
定时任务脚本 - 用于日常质控数据上报
支持读取最新数据目录、自动生成当天报告、支持 cron 调度

用法:
    python scripts/run_analysis.py                    # 自动发现最新数据，分析当天
    python scripts/run_analysis.py --days 7          # 分析最近7天数据
    python scripts/run_analysis.py --date 2026-03-25  # 分析指定日期
    python scripts/run_analysis.py --data-dir ./data  # 指定数据目录

Crontab 示例:
    # 每天早上8点运行危急值分析
    0 8 * * * cd /path/to/critical-value-chain-tracker && python scripts/run_analysis.py -o ./reports/$(date +\%Y\%m\%d)

    # 每周一早上8点生成上周汇总报告
    0 8 * * 1 cd /path/to/critical-value-chain-tracker && python scripts/run_analysis.py --days 7 -o ./reports/weekly_$(date +\%Y\%m\%d)
"""

import os
import sys
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List
import shutil

# 添加项目根目录到 path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.data_loader import DataLoader, DataLoaderError
from src.chain_builder import ChainBuilder
from src.breakpoint_detector import BreakpointDetector
from src.statistics import StatisticsAnalyzer
from src.formatters.cli_formatter import CLIFormatter
from src.formatters.html_formatter import HTMLFormatter
from src.exporters.csv_exporter import CSVExporter
from src.exporters.excel_exporter import ExcelExporter

# 导入配置
try:
    import config
    DEFAULT_DATA_DIR = config.DATA_DIR
    DEFAULT_THRESHOLDS = config.THRESHOLDS
except ImportError:
    DEFAULT_DATA_DIR = "./data"
    DEFAULT_THRESHOLDS = {"NOTIFIED": 5, "ACKNOWLEDGED": 15, "HANDLED": 30}


def find_latest_data_dir(base_dir: str = "./data") -> Optional[str]:
    """
    自动发现最新数据目录

    策略:
    1. 查找以日期命名的目录（如 2026-03-25）
    2. 查找以 YYYYMMDD 命名的目录
    3. 返回最新日期的目录

    Args:
        base_dir: 数据根目录

    Returns:
        最新数据目录路径，或 None
    """
    base_path = Path(base_dir)
    if not base_path.exists():
        return None

    date_dirs = []
    for item in base_path.iterdir():
        if not item.is_dir():
            continue
        name = item.name
        # 匹配日期格式: 2026-03-25 或 20260325
        for fmt in ("%Y-%m-%d", "%Y%m%d"):
            try:
                datetime.strptime(name, fmt)
                date_dirs.append((item, datetime.strptime(name, fmt)))
                break
            except ValueError:
                continue

    if not date_dirs:
        return None

    # 返回最新日期的目录
    date_dirs.sort(key=lambda x: x[1], reverse=True)
    return str(date_dirs[0][0])


def infer_date_range(
    target_date: Optional[datetime] = None,
    days: Optional[int] = None
) -> tuple:
    """
    自动推断分析日期范围

    Args:
        target_date: 目标日期（默认今天）
        days: 分析天数（默认1天）

    Returns:
        (start_date, end_date) 元组
    """
    if target_date is None:
        target_date = datetime.now()

    if days is None:
        days = 1

    end_date = target_date
    start_date = target_date - timedelta(days=days - 1)

    return start_date, end_date


def find_data_files_for_date(
    data_dir: str,
    target_date: datetime
) -> tuple:
    """
    查找指定日期的数据文件

    Args:
        data_dir: 数据目录
        target_date: 目标日期

    Returns:
        (critical_value_file, confirmation_file)
    """
    data_path = Path(data_dir)

    # 日期格式变体
    date_str1 = target_date.strftime("%Y-%m-%d")
    date_str2 = target_date.strftime("%Y%m%d")

    cv_file = None
    cf_file = None

    cv_patterns = ["critical", "危急值", "lab", "检验"]
    cf_patterns = ["confirm", "确认", "his"]

    # 先在目标日期目录中查找
    date_dir1 = data_path / date_str1
    date_dir2 = data_path / date_str2

    for date_dir in [date_dir1, date_dir2]:
        if not date_dir.exists():
            continue

        for file_path in date_dir.glob("*"):
            if not file_path.is_file():
                continue

            name_lower = file_path.stem.lower()

            if cv_file is None:
                for pattern in cv_patterns:
                    if pattern.lower() in name_lower:
                        cv_file = file_path
                        break

            if cf_file is None:
                for pattern in cf_patterns:
                    if pattern.lower() in name_lower:
                        cf_file = file_path
                        break

        if cv_file and cf_file:
            break

    # 如果在日期目录中没找到，在根目录中查找
    if cv_file is None or cf_file is None:
        for file_path in data_path.glob("*"):
            if not file_path.is_file():
                continue

            name_lower = file_path.stem.lower()

            if cv_file is None:
                for pattern in cv_patterns:
                    if pattern.lower() in name_lower:
                        cv_file = file_path
                        break

            if cf_file is None:
                for pattern in cf_patterns:
                    if pattern.lower() in name_lower:
                        cf_file = file_path
                        break

    return cv_file, cf_file


def run_analysis_for_date(
    data_dir: str,
    output_dir: str,
    target_date: datetime,
    output_format: str = "both",
    verbose: bool = False
) -> bool:
    """
    对指定日期运行分析

    Args:
        data_dir: 数据目录
        output_dir: 输出目录
        target_date: 目标日期
        output_format: 输出格式
        verbose: 详细模式

    Returns:
        是否成功
    """
    from src.models import ThresholdConfig

    print(f"[{target_date.strftime('%Y-%m-%d')}] 开始分析...")

    # 查找数据文件
    cv_file, cf_file = find_data_files_for_date(data_dir, target_date)

    if cv_file is None or cf_file is None:
        print(f"[{target_date.strftime('%Y-%m-%d')}] 警告: 未找到数据文件，跳过")
        return False

    print(f"[{target_date.strftime('%Y-%m-%d')}] 数据文件: {cv_file.name}, {cf_file.name}")

    # 创建输出目录
    date_str = target_date.strftime("%Y%m%d")
    date_output_dir = Path(output_dir) / date_str
    date_output_dir.mkdir(parents=True, exist_ok=True)

    # 初始化组件
    data_loader = DataLoader()
    chain_builder = ChainBuilder()
    breakpoint_detector = BreakpointDetector(
        threshold_config=ThresholdConfig(
            notified_threshold=float(DEFAULT_THRESHOLDS.get("NOTIFIED", 5)),
            acknowledged_threshold=float(DEFAULT_THRESHOLDS.get("ACKNOWLEDGED", 15)),
            handled_threshold=float(DEFAULT_THRESHOLDS.get("HANDLED", 30)),
        )
    )
    stats_analyzer = StatisticsAnalyzer()

    # 加载数据
    try:
        cv_events = data_loader.load_critical_values(str(cv_file))
        cf_events = data_loader.load_confirmations(str(cf_file))
    except DataLoaderError as e:
        print(f"[{target_date.strftime('%Y-%m-%d')}] 数据加载失败: {e}")
        return False

    print(f"[{target_date.strftime('%Y-%m-%d')}] 加载: {len(cv_events)} 条危急值, {len(cf_events)} 条确认")

    # 构建链路
    chains = chain_builder.build_chains(cv_events, cf_events)
    print(f"[{target_date.strftime('%Y-%m-%d')}] 链路: {len(chains)} 条")

    # 统计分析
    overall_stats = stats_analyzer.analyze(chains)
    dept_stats = stats_analyzer.analyze_by_dept(chains)
    item_stats = stats_analyzer.analyze_by_test_item(chains)
    period_stats = stats_analyzer.analyze_by_time_period(chains)
    weekday_stats = stats_analyzer.analyze_by_weekday(chains)

    # 断点检测
    breakpoints = breakpoint_detector.detect_breakpoints(chains)
    print(f"[{target_date.strftime('%Y-%m-%d')}] 断点: {len(breakpoints)} 个")

    # 生成报告
    if output_format in ("html", "both"):
        html_formatter = HTMLFormatter()
        html_output = date_output_dir / "report.html"
        html_formatter.generate_report(
            chains=chains,
            overall_stats=overall_stats,
            dept_stats=dept_stats,
            item_stats=item_stats,
            period_stats=period_stats,
            weekday_stats=weekday_stats,
            breakpoints=breakpoints,
            output_path=str(html_output),
            title=f"危急值链路追踪报告 - {target_date.strftime('%Y-%m-%d')}",
        )
        print(f"[{target_date.strftime('%Y-%m-%d')}] HTML报告: {html_output}")

    # 导出CSV
    csv_exporter = CSVExporter()
    csv_output = date_output_dir / "chains.csv"
    csv_exporter.export_chains(chains, str(csv_output))
    print(f"[{target_date.strftime('%Y-%m-%d')}] CSV导出: {csv_output}")

    # 导出Excel
    excel_exporter = ExcelExporter()
    excel_output = date_output_dir / "statistics.xlsx"
    excel_exporter.export_statistics(
        output_path=str(excel_output),
        overall_stats=overall_stats,
        dept_stats=dept_stats,
        item_stats=item_stats,
        period_stats=period_stats,
        weekday_stats=weekday_stats,
        breakpoints=breakpoints,
        title=f"危急值链路追踪统计报告 - {target_date.strftime('%Y-%m-%d')}",
    )
    print(f"[{target_date.strftime('%Y-%m-%d')}] Excel导出: {excel_output}")

    # 输出CLI摘要
    if output_format in ("cli", "both"):
        print()
        print(f"[{target_date.strftime('%Y-%m-%d')}] 统计摘要:")
        print(f"  总危急值数: {overall_stats.total_count}")
        print(f"  确认率: {overall_stats.confirmation_rate:.1%}")
        print(f"  断链数: {overall_stats.broken_count}")
        print(f"  超时数: {overall_stats.timeout_count}")

    return True


def main():
    parser = argparse.ArgumentParser(
        description="危急值链路追踪定时任务脚本 - 用于日常质控数据上报",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    parser.add_argument(
        "--data-dir",
        "-d",
        default=None,
        help="数据目录路径（默认从 config.py 读取）"
    )
    parser.add_argument(
        "--output",
        "-o",
        default="./reports",
        help="输出目录（默认 ./reports）"
    )
    parser.add_argument(
        "--date",
        "-D",
        type=str,
        default=None,
        help="指定分析日期（格式: YYYY-MM-DD），默认当天"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="分析最近N天数据（默认1天）"
    )
    parser.add_argument(
        "--format",
        "-f",
        choices=["cli", "html", "both"],
        default="both",
        help="输出格式（默认 both）"
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="详细输出模式"
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="自动发现最新数据目录"
    )

    args = parser.parse_args()

    # 确定数据目录
    if args.latest:
        data_dir = find_latest_data_dir(args.data_dir or DEFAULT_DATA_DIR)
        if data_dir is None:
            print("错误: 无法自动发现最新数据目录")
            sys.exit(1)
        print(f"自动发现最新数据目录: {data_dir}")
    else:
        data_dir = args.data_dir or DEFAULT_DATA_DIR

    # 确定日期范围
    target_date = None
    if args.date:
        try:
            target_date = datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            print(f"错误: 日期格式不正确，请使用 YYYY-MM-DD 格式: {args.date}")
            sys.exit(1)

    start_date, end_date = infer_date_range(target_date, args.days)

    # 创建输出目录
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 按日期循环分析
    current_date = start_date
    success_count = 0
    fail_count = 0

    print(f"分析日期范围: {start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')}")
    print(f"数据目录: {data_dir}")
    print(f"输出目录: {output_dir}")
    print()

    while current_date <= end_date:
        success = run_analysis_for_date(
            data_dir=data_dir,
            output_dir=str(output_dir),
            target_date=current_date,
            output_format=args.format,
            verbose=args.verbose
        )
        if success:
            success_count += 1
        else:
            fail_count += 1
        current_date += timedelta(days=1)

    # 输出汇总
    print()
    print("=" * 50)
    print(f"分析完成: 成功 {success_count} 天, 失败 {fail_count} 天")
    print(f"报告目录: {output_dir}")

    # 生成汇总报告（如果分析多天）
    if args.days and args.days > 1:
        print()
        print("正在生成汇总报告...")

        # 收集所有链家和统计数据
        all_chains = []
        all_breakpoints = []
        total_overall = None

        current_date = start_date
        while current_date <= end_date:
            date_str = current_date.strftime("%Y%m%d")
            date_dir = output_dir / date_str

            # 尝试加载该日期的数据重新分析（简化处理）
            cv_file, cf_file = find_data_files_for_date(data_dir, current_date)
            if cv_file and cf_file:
                data_loader = DataLoader()
                chain_builder = ChainBuilder()
                from src.models import ThresholdConfig
                breakpoint_detector = BreakpointDetector(
                    threshold_config=ThresholdConfig(
                        notified_threshold=float(DEFAULT_THRESHOLDS.get("NOTIFIED", 5)),
                        acknowledged_threshold=float(DEFAULT_THRESHOLDS.get("ACKNOWLEDGED", 15)),
                        handled_threshold=float(DEFAULT_THRESHOLDS.get("HANDLED", 30)),
                    )
                )

                cv_events = data_loader.load_critical_values(str(cv_file))
                cf_events = data_loader.load_confirmations(str(cf_file))
                chains = chain_builder.build_chains(cv_events, cf_events)
                breakpoints = breakpoint_detector.detect_breakpoints(chains)
                all_chains.extend(chains)
                all_breakpoints.extend(breakpoints)

            current_date += timedelta(days=1)

        if all_chains:
            stats_analyzer = StatisticsAnalyzer()
            overall_stats = stats_analyzer.analyze(all_chains)
            dept_stats = stats_analyzer.analyze_by_dept(all_chains)
            item_stats = stats_analyzer.analyze_by_test_item(all_chains)
            period_stats = stats_analyzer.analyze_by_time_period(all_chains)
            weekday_stats = stats_analyzer.analyze_by_weekday(all_chains)

            # 生成汇总HTML
            html_formatter = HTMLFormatter()
            summary_html = output_dir / f"summary_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}.html"
            html_formatter.generate_report(
                chains=all_chains[:100],  # 限制数量避免过大
                overall_stats=overall_stats,
                dept_stats=dept_stats,
                item_stats=item_stats,
                period_stats=period_stats,
                weekday_stats=weekday_stats,
                breakpoints=all_breakpoints[:50],
                output_path=str(summary_html),
                title=f"危急值链路追踪汇总报告 - {start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')}",
            )

            # 导出汇总Excel
            excel_exporter = ExcelExporter()
            summary_excel = output_dir / f"summary_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}.xlsx"
            excel_exporter.export_statistics(
                output_path=str(summary_excel),
                overall_stats=overall_stats,
                dept_stats=dept_stats,
                item_stats=item_stats,
                period_stats=period_stats,
                weekday_stats=weekday_stats,
                breakpoints=all_breakpoints,
                title=f"危急值链路追踪汇总报告 - {start_date.strftime('%Y-%m-%d')} ~ {end_date.strftime('%Y-%m-%d')}",
            )

            print(f"汇总HTML: {summary_html}")
            print(f"汇总Excel: {summary_excel}")

    sys.exit(0 if fail_count == 0 else 1)


if __name__ == "__main__":
    main()
