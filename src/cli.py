"""
命令行入口模块
使用 click 库提供 CLI 界面
支持数据加载、链路分析、报告生成
"""

import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional, List
import importlib.util

import click
from rich.console import Console

# 导入项目模块
from src.data_loader import DataLoader, DataLoaderError
from src.chain_builder import ChainBuilder
from src.breakpoint_detector import BreakpointDetector
from src.statistics import StatisticsAnalyzer
from src.models import ThresholdConfig, DataFieldMapping
from src.formatters.cli_formatter import CLIFormatter
from src.formatters.html_formatter import HTMLFormatter
from src.exporters.csv_exporter import CSVExporter
from src.exporters.excel_exporter import ExcelExporter
from src.logger import setup_logger, get_logger

# 导入 config（位于项目根目录）
_project_root = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("config", _project_root / "config.py")
config = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(config)


console = Console()


def load_threshold_config(config_path: Optional[str] = None, main_config_path: Optional[str] = None) -> ThresholdConfig:
    """
    加载阈值配置

    Args:
        config_path: 阈值配置文件路径（YAML格式，仅包含阈值覆盖）
        main_config_path: 主配置文件路径（YAML格式，包含完整配置）

    Returns:
        ThresholdConfig 对象
    """
    # 确定使用的配置文件路径
    effective_config_path = config_path or main_config_path

    if effective_config_path and os.path.exists(effective_config_path):
        # 从配置文件加载
        try:
            import yaml
            with open(effective_config_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f)

            thresholds = cfg.get("thresholds", {})
            dept_overrides = cfg.get("dept_overrides", {})
            item_overrides = cfg.get("item_overrides", {})

            # 支持 departments 节点下的 thresholds 配置
            departments = cfg.get("departments", [])
            for dept in departments:
                if isinstance(dept, dict) and "name" in dept:
                    name = dept["name"]
                    if "thresholds" in dept:
                        dept_overrides[name] = dept["thresholds"]

            return ThresholdConfig(
                notified_threshold=thresholds.get("notified_threshold",
                    thresholds.get("notified", 5.0)),
                acknowledged_threshold=thresholds.get("acknowledged_threshold",
                    thresholds.get("acknowledged", 15.0)),
                handled_threshold=thresholds.get("handled_threshold",
                    thresholds.get("handled", 30.0)),
                dept_overrides=dept_overrides,
                item_overrides=item_overrides,
            )
        except Exception:
            # 配置文件解析失败，使用默认配置
            pass

    # 使用默认配置
    return ThresholdConfig(
        notified_threshold=config.THRESHOLDS.get("NOTIFIED", 5.0),
        acknowledged_threshold=config.THRESHOLDS.get("ACKNOWLEDGED", 15.0),
        handled_threshold=config.THRESHOLDS.get("HANDLED", 30.0),
    )


def discover_data_files(data_dir: str) -> tuple:
    """
    自动发现数据目录中的危急值和确认数据文件

    Args:
        data_dir: 数据目录路径

    Returns:
        (critical_value_file, confirmation_file) 或 (None, None)
    """
    data_path = Path(data_dir)

    cv_file = None
    cf_file = None

    # 常见的文件名模式
    cv_patterns = ["critical", "危急值", "lab", "检验"]
    cf_patterns = ["confirm", "确认", "his"]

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


def run_analysis(
    data_dir: str,
    output: Optional[str],
    output_format: str,
    dept_filter: Optional[str],
    threshold_config_path: Optional[str],
    main_config_path: Optional[str],
    verbose: bool,
    log_level: str,
    export_csv: Optional[str] = None,
    export_excel: Optional[str] = None,
):
    """
    执行完整分析流程

    Args:
        data_dir: 数据目录
        output: 输出路径
        output_format: 输出格式 (cli/html/both)
        dept_filter: 科室过滤
        threshold_config_path: 阈值配置文件路径
        verbose: 是否详细模式
        log_level: 日志级别
    """
    # 初始化日志
    logger = setup_logger(name="critical_value_tracker", log_level=log_level)
    logger.info("=" * 50)
    logger.info("危急值链路追踪器启动")
    logger.info(f"数据目录: {data_dir}")
    logger.info(f"日志级别: {log_level}")
    logger.info("=" * 50)

    # 确保输出目录存在
    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    # 发现数据文件
    logger.debug("开始发现数据文件")
    cv_file, cf_file = discover_data_files(data_dir)

    if cv_file is None or cf_file is None:
        logger.warning(f"未能在 {data_dir} 中自动发现数据文件")
        console.print(
            f"[yellow]警告：未能在 {data_dir} 中自动发现数据文件[/yellow]"
        )
        console.print("[yellow]请使用 --cv-file 和 --cf-file 参数指定文件路径[/yellow]")
        # 尝试直接使用目录中的所有 CSV 文件
        data_path = Path(data_dir)
        csv_files = list(data_path.glob("*.csv"))
        if len(csv_files) >= 2:
            cv_file = csv_files[0]
            cf_file = csv_files[1]
        else:
            logger.error("数据文件不足，无法继续分析")
            console.print("[red]错误：数据文件不足[/red]")
            console.print(f"[red]需要至少 2 个 CSV 文件（危急值和确认记录），当前只有 {len(csv_files)} 个[/red]")
            sys.exit(1)

    logger.info(f"危急值文件: {cv_file}")
    logger.info(f"确认记录文件: {cf_file}")
    console.print(f"[cyan]危急值文件: {cv_file}[/cyan]")
    console.print(f"[cyan]确认记录文件: {cf_file}[/cyan]")

    # 加载阈值配置
    threshold_cfg = load_threshold_config(threshold_config_path, main_config_path)
    logger.debug("阈值配置加载完成")

    # 初始化组件
    data_loader = DataLoader()
    chain_builder = ChainBuilder()
    breakpoint_detector = BreakpointDetector(threshold_config=threshold_cfg)
    stats_analyzer = StatisticsAnalyzer()
    cli_formatter = CLIFormatter(verbose=verbose)
    html_formatter = HTMLFormatter()

    # 加载数据
    logger.debug("开始加载数据")
    console.print("[cyan]正在加载数据...[/cyan]")
    try:
        cv_events = data_loader.load_critical_values(cv_file)
        cf_events = data_loader.load_confirmations(cf_file)
        logger.info(f"数据加载完成: {len(cv_events)} 条危急值记录, {len(cf_events)} 条确认记录")
    except DataLoaderError as e:
        logger.error(f"数据加载失败: {e}")
        console.print(f"[red]数据加载失败: {e}[/red]")
        sys.exit(1)

    console.print(f"[green]加载完成: {len(cv_events)} 条危急值记录, {len(cf_events)} 条确认记录[/green]")

    # 构建链路
    logger.debug("开始构建链路")
    console.print("[cyan]正在构建链路...[/cyan]")
    chains = chain_builder.build_chains(cv_events, cf_events)
    logger.info(f"链路构建完成: 共 {len(chains)} 条链路")

    # 科室过滤
    if dept_filter:
        chains = [c for c in chains if c.dept == dept_filter]
        logger.info(f"科室过滤 [{dept_filter}] 后: {len(chains)} 条链路")
        console.print(f"[cyan]科室过滤后: {len(chains)} 条链路[/cyan]")

    console.print(f"[green]链路构建完成: 共 {len(chains)} 条链路[/green]")

    # 统计分析
    logger.debug("开始统计分析")
    console.print("[cyan]正在进行统计分析...[/cyan]")
    overall_stats = stats_analyzer.analyze(chains)
    dept_stats = stats_analyzer.analyze_by_dept(chains)
    item_stats = stats_analyzer.analyze_by_test_item(chains)
    period_stats = stats_analyzer.analyze_by_time_period(chains)
    weekday_stats = stats_analyzer.analyze_by_weekday(chains)
    logger.info("统计分析完成")

    # 断点检测
    logger.debug("开始检测断点")
    console.print("[cyan]正在检测断点...[/cyan]")
    breakpoints = breakpoint_detector.detect_breakpoints(chains)
    logger.info(f"断点检测完成: 发现 {len(breakpoints)} 个断点")

    console.print(f"[green]分析完成: 发现 {len(breakpoints)} 个断点[/green]")

    # 输出结果
    if output_format in ("cli", "both"):
        cli_formatter.print_header(
            "危急值链路追踪报告",
            f"分析时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        )

        # 整体统计
        cli_formatter.print_overall_statistics(overall_stats)

        # 告警信息
        cli_formatter.print_alerts(breakpoints, max_alerts=20)

        # 科室统计
        cli_formatter.print_dept_statistics(dept_stats, limit=10)

        # 检验项目统计
        cli_formatter.print_test_item_statistics(item_stats, limit=10)

        # 时段统计
        cli_formatter.print_time_period_statistics(period_stats)

        # 链路详情（只显示前10条）
        cli_formatter.print_chains_table(chains, max_rows=10)

    if output_format in ("html", "both"):
        # 生成 HTML 报告
        if output:
            html_output = output if output.endswith(".html") else str(Path(output) / "report.html")
        else:
            html_output = str(Path.cwd() / "critical_value_report.html")

        logger.debug(f"开始生成 HTML 报告: {html_output}")
        console.print(f"[cyan]正在生成 HTML 报告: {html_output}[/cyan]")

        html_formatter.generate_report(
            chains=chains,
            overall_stats=overall_stats,
            dept_stats=dept_stats,
            item_stats=item_stats,
            period_stats=period_stats,
            weekday_stats=weekday_stats,
            breakpoints=breakpoints,
            output_path=html_output,
            title="危急值链路追踪报告",
        )

        logger.info(f"HTML 报告已生成: {html_output}")
        cli_formatter.print_success(f"HTML 报告已生成: {html_output}")

    # 导出CSV链路详情
    if export_csv:
        logger.debug(f"开始导出链路详情CSV: {export_csv}")
        console.print(f"[cyan]正在导出链路详情CSV: {export_csv}[/cyan]")
        csv_exporter = CSVExporter()
        try:
            csv_exporter.export_chains(chains, export_csv)
            logger.info(f"CSV 导出完成: {export_csv}")
            cli_formatter.print_success(f"CSV 导出完成: {export_csv}")
        except Exception as e:
            logger.error(f"CSV 导出失败: {e}")
            cli_formatter.print_error(f"CSV 导出失败: {e}")

    # 导出Excel统计报告
    if export_excel:
        logger.debug(f"开始导出统计报告Excel: {export_excel}")
        console.print(f"[cyan]正在导出统计报告Excel: {export_excel}[/cyan]")
        excel_exporter = ExcelExporter()
        try:
            excel_exporter.export_statistics(
                output_path=export_excel,
                overall_stats=overall_stats,
                dept_stats=dept_stats,
                item_stats=item_stats,
                period_stats=period_stats,
                weekday_stats=weekday_stats,
                breakpoints=breakpoints,
                title="危急值链路追踪统计报告",
            )
            logger.info(f"Excel 导出完成: {export_excel}")
            cli_formatter.print_success(f"Excel 导出完成: {export_excel}")
        except Exception as e:
            logger.error(f"Excel 导出失败: {e}")
            cli_formatter.print_error(f"Excel 导出失败: {e}")

    # 打印统计摘要
    if output_format == "cli":
        console.print()
        console.print(f"[bold cyan]统计摘要[/bold cyan]")
        console.print(f"  总危急值数: {overall_stats.total_count}")
        console.print(f"  确认率: {overall_stats.confirmation_rate:.1%}")
        console.print(f"  平均响应时长: {overall_stats.avg_response_time:.1f}分钟" if overall_stats.avg_response_time else "  平均响应时长: N/A")
        console.print(f"  断链数: {overall_stats.broken_count}")
        console.print(f"  超时数: {overall_stats.timeout_count}")

    logger.info("危急值链路追踪器执行完成")


@click.command()
@click.option(
    "--data-dir",
    "-d",
    default="./data/sample",
    help="数据目录路径（包含危急值和确认记录文件）",
)
@click.option(
    "--cv-file",
    help="危急值数据文件路径（CSV/Excel/JSON）",
)
@click.option(
    "--cf-file",
    help="确认记录数据文件路径（CSV/Excel/JSON）",
)
@click.option(
    "--output",
    "-o",
    default=None,
    help="输出路径（文件或目录）",
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["cli", "html", "both"]),
    default="cli",
    help="输出格式：cli（终端输出）、html（HTML报告）、both（两者都）",
)
@click.option(
    "--dept",
    "-D",
    "dept_filter",
    default=None,
    help="按科室名称过滤（如：心内科、急诊科、ICU）",
)
@click.option(
    "--threshold-config",
    "-t",
    "threshold_config",
    default=None,
    help="阈值配置文件路径（YAML格式，仅包含阈值覆盖）",
)
@click.option(
    "--config",
    "-c",
    "main_config",
    default=None,
    help="主配置文件路径（YAML格式，包含科室/阈值/字段映射等完整配置）",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="详细输出模式",
)
@click.option(
    "--export-csv",
    "export_csv",
    default=None,
    help="导出链路详情为CSV文件路径（供质控科存档）",
)
@click.option(
    "--export-excel",
    "export_excel",
    default=None,
    help="导出统计报告为Excel文件路径（供汇报使用）",
)
@click.option(
    "--log-level",
    "-l",
    "log_level",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"]),
    default="INFO",
    help="日志级别 (DEBUG/INFO/WARNING/ERROR)",
)
@click.version_option(version="1.0.0", prog_name="critical-value-chain-tracker")
def cli(
    data_dir: str,
    cv_file: Optional[str],
    cf_file: Optional[str],
    output: Optional[str],
    output_format: str,
    dept_filter: Optional[str],
    threshold_config: Optional[str],
    main_config: Optional[str],
    verbose: bool,
    log_level: str,
    export_csv: Optional[str] = None,
    export_excel: Optional[str] = None,
):
    """
    危急值链路追踪器

    提取检验系统危急值推送日志和HIS确认时间戳，
    构建每个危急值从发出到确认的完整链路图，
    识别确认率最低的科室/时段/疾病类型，
    生成质控整改建议。

    \b
    示例：
      python -m src.cli --data-dir ./data/sample
      python -m src.cli -d ./data/sample -f html -o ./output/report.html
      python -m src.cli -d ./data/sample -D 心内科 -v
      python -m src.cli -d ./data/sample -c config.yaml
    """
    # 如果指定了单独的文件，使用指定文件；否则自动发现
    if cv_file is None or cf_file is None:
        discovered_cv, discovered_cf = discover_data_files(data_dir)
        if cv_file is None:
            cv_file = str(discovered_cv) if discovered_cv else None
        if cf_file is None:
            cf_file = str(discovered_cf) if discovered_cf else None

    # 如果仍找不到数据文件，退出
    if cv_file is None or cf_file is None:
        console.print("[red]错误：未找到数据文件[/red]")
        console.print("[yellow]请使用 --cv-file 和 --cf-file 参数指定文件路径[/yellow]")
        sys.exit(1)

    # 执行分析
    run_analysis(
        data_dir=data_dir,
        output=output,
        output_format=output_format,
        dept_filter=dept_filter,
        threshold_config_path=threshold_config,
        main_config_path=main_config,
        verbose=verbose,
        log_level=log_level,
        export_csv=export_csv,
        export_excel=export_excel,
    )


if __name__ == "__main__":
    cli()
