"""
主程序入口模块
整合数据加载→链路构建→断点检测→统计分析→输出格式化完整流程
支持进度显示和友好错误提示
"""

import sys
import traceback
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn, TimeRemainingColumn

# 导入项目模块
from .data_loader import DataLoader, DataLoaderError
from .chain_builder import ChainBuilder
from .breakpoint_detector import BreakpointDetector
from .statistics import StatisticsAnalyzer
from .models import ThresholdConfig, ChainLink
from .formatters.cli_formatter import CLIFormatter
from .formatters.html_formatter import HTMLFormatter
from .logger import setup_logger, get_logger

# 导入配置
try:
    import config
    DEFAULT_THRESHOLDS = config.THRESHOLDS
    DEFAULT_DATA_DIR = config.DATA_DIR
except ImportError:
    DEFAULT_THRESHOLDS = {
        "NOTIFIED": 5,
        "ACKNOWLEDGED": 15,
        "HANDLED": 30,
    }
    DEFAULT_DATA_DIR = "./data"


console = Console()


def init_logger(log_level: str = "INFO") -> None:
    """
    初始化全局日志记录器

    Args:
        log_level: 日志级别
    """
    setup_logger(name="critical_value_tracker", log_level=log_level)


class AnalysisError(Exception):
    """分析过程异常"""
    pass


class MainRunner:
    """
    主程序运行器
    整合完整分析流程
    """

    def __init__(
        self,
        data_dir: str = None,
        cv_file: str = None,
        cf_file: str = None,
        output: str = None,
        output_format: str = "cli",
        dept_filter: str = None,
        threshold_config: ThresholdConfig = None,
        verbose: bool = False,
    ):
        """
        初始化主运行器

        Args:
            data_dir: 数据目录路径
            cv_file: 危急值数据文件路径
            cf_file: 确认记录数据文件路径
            output: 输出路径
            output_format: 输出格式 (cli/html/both)
            dept_filter: 科室过滤
            threshold_config: 阈值配置
            verbose: 是否详细模式
        """
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.cv_file = cv_file
        self.cf_file = cf_file
        self.output = output
        self.output_format = output_format
        self.dept_filter = dept_filter
        self.threshold_config = threshold_config or self._create_default_threshold_config()
        self.verbose = verbose

        # 初始化组件
        self.data_loader = DataLoader()
        self.chain_builder = ChainBuilder()
        self.breakpoint_detector = BreakpointDetector(threshold_config=self.threshold_config)
        self.stats_analyzer = StatisticsAnalyzer()
        self.cli_formatter = CLIFormatter(verbose=verbose)
        self.html_formatter = HTMLFormatter()

        # 分析结果
        self.chains: List[ChainLink] = []
        self.breakpoints: List[Any] = []
        self.overall_stats = None
        self.dept_stats = []
        self.item_stats = []
        self.period_stats = []
        self.weekday_stats = []

    def _create_default_threshold_config(self) -> ThresholdConfig:
        """创建默认阈值配置"""
        return ThresholdConfig(
            notified_threshold=float(DEFAULT_THRESHOLDS.get("NOTIFIED", 5)),
            acknowledged_threshold=float(DEFAULT_THRESHOLDS.get("ACKNOWLEDGED", 15)),
            handled_threshold=float(DEFAULT_THRESHOLDS.get("HANDLED", 30)),
        )

    def _discover_data_files(self) -> tuple:
        """
        自动发现数据目录中的危急值和确认数据文件

        Returns:
            (critical_value_file, confirmation_file) 或 (None, None)
        """
        data_path = Path(self.data_dir)

        if not data_path.exists():
            raise AnalysisError(f"数据目录不存在: {self.data_dir}")

        cv_file = self.cv_file
        cf_file = self.cf_file

        # 如果已指定文件，直接返回
        if cv_file and cf_file:
            return cv_file, cf_file

        # 自动发现
        cv_patterns = ["critical", "危急值", "lab", "检验"]
        cf_patterns = ["confirm", "确认", "his"]

        for file_path in data_path.glob("*"):
            if not file_path.is_file():
                continue

            name_lower = file_path.stem.lower()

            if cv_file is None:
                for pattern in cv_patterns:
                    if pattern.lower() in name_lower:
                        cv_file = str(file_path)
                        break

            if cf_file is None:
                for pattern in cf_patterns:
                    if pattern.lower() in name_lower:
                        cf_file = str(file_path)
                        break

        return cv_file, cf_file

    def run(self) -> bool:
        """
        执行完整分析流程

        Returns:
            是否成功
        """
        logger = get_logger("critical_value_tracker")
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                TimeRemainingColumn(),
                console=console,
            ) as progress:
                # 步骤 1: 发现数据文件
                logger.info("开始执行危急值链路分析")
                task_discover = progress.add_task("[cyan]发现数据文件...", total=None)
                cv_file, cf_file = self._discover_data_files()
                progress.update(task_discover, completed=True)

                if not cv_file or not cf_file:
                    logger.error(f"未能在 {self.data_dir} 中自动发现数据文件")
                    raise AnalysisError(
                        f"未能在 {self.data_dir} 中自动发现数据文件\n"
                        "请使用 --cv-file 和 --cf-file 参数指定文件路径"
                    )

                logger.info(f"发现危急值文件: {cv_file}")
                logger.info(f"发现确认记录文件: {cf_file}")
                console.print(f"[dim]危急值文件: {cv_file}[/dim]")
                console.print(f"[dim]确认记录文件: {cf_file}[/dim]")

                # 步骤 2: 加载数据
                logger.debug("开始加载数据")
                task_load = progress.add_task("[cyan]加载数据...", total=100)
                cv_events, cf_events = self._load_data(cv_file, cf_file)
                progress.update(task_load, completed=100)
                logger.info(f"数据加载完成: {len(cv_events)} 条危急值记录, {len(cf_events)} 条确认记录")
                console.print(f"[green]✓[/green] 加载完成: {len(cv_events)} 条危急值记录, {len(cf_events)} 条确认记录")

                # 步骤 3: 构建链路
                logger.debug("开始构建链路")
                task_build = progress.add_task("[cyan]构建链路...", total=100)
                chains = self.chain_builder.build_chains(cv_events, cf_events)
                progress.update(task_build, completed=100)
                logger.info(f"链路构建完成: 共 {len(chains)} 条链路")
                console.print(f"[green]✓[/green] 链路构建完成: 共 {len(chains)} 条链路")

                # 步骤 4: 科室过滤
                if self.dept_filter:
                    chains = [c for c in chains if c.dept == self.dept_filter]
                    logger.info(f"科室过滤 [{self.dept_filter}] 后: {len(chains)} 条链路")
                    console.print(f"[cyan]科室过滤后: {len(chains)} 条链路[/cyan]")

                self.chains = chains

                # 步骤 5: 统计分析
                logger.debug("开始统计分析")
                task_stats = progress.add_task("[cyan]统计分析...", total=100)
                self.overall_stats = self.stats_analyzer.analyze(chains)
                self.dept_stats = self.stats_analyzer.analyze_by_dept(chains)
                self.item_stats = self.stats_analyzer.analyze_by_test_item(chains)
                self.period_stats = self.stats_analyzer.analyze_by_time_period(chains)
                self.weekday_stats = self.stats_analyzer.analyze_by_weekday(chains)
                progress.update(task_stats, completed=100)
                logger.info("统计分析完成")

                # 步骤 6: 断点检测
                logger.debug("开始检测断点")
                task_breakpoint = progress.add_task("[cyan]检测断点...", total=100)
                self.breakpoints = self.breakpoint_detector.detect_breakpoints(chains)
                progress.update(task_breakpoint, completed=100)
                logger.info(f"断点检测完成: 发现 {len(self.breakpoints)} 个断点")
                console.print(f"[green]✓[/green] 分析完成: 发现 {len(self.breakpoints)} 个断点")

                # 步骤 7: 输出结果
                logger.debug("开始输出结果")
                task_output = progress.add_task("[cyan]输出结果...", total=100)
                self._output_results()
                progress.update(task_output, completed=100)
                logger.info("结果输出完成")

            # 打印统计摘要
            self._print_summary()
            logger.info("危急值链路分析完成")

            return True

        except DataLoaderError as e:
            logger.error(f"数据加载失败: {e}")
            console.print(f"[red]数据加载失败[/red]")
            console.print(f"[red]错误: {e}[/red]")
            console.print("\n[yellow]提示:[/yellow]")
            console.print("  - 检查数据文件路径是否正确")
            console.print("  - 检查 CSV 文件编码（支持 utf-8、gbk、gb18030）")
            console.print("  - 检查必需字段是否存在")
            return False

        except AnalysisError as e:
            logger.error(f"分析错误: {e}")
            console.print(f"[red]分析错误[/red]")
            console.print(f"[red]错误: {e}[/red]")
            return False

        except KeyboardInterrupt:
            logger.warning("用户中断分析流程")
            console.print("\n[yellow]用户中断[/yellow]")
            return False

        except Exception as e:
            logger.error(f"未知错误: {e}", exc_info=True)
            console.print(f"[red]未知错误[/red]")
            console.print(f"[red]错误: {e}[/red]")
            if self.verbose:
                console.print("\n[gray]详细错误信息:[/gray]")
                console.print(traceback.format_exc())
            return False

    def _load_data(self, cv_file: str, cf_file: str) -> tuple:
        """
        加载数据

        Args:
            cv_file: 危急值文件路径
            cf_file: 确认记录文件路径

        Returns:
            (危急值事件列表, 确认事件列表)
        """
        cv_path = Path(cv_file)
        cf_path = Path(cf_file)

        if not cv_path.exists():
            raise DataLoaderError(f"危急值文件不存在: {cv_file}")
        if not cf_path.exists():
            raise DataLoaderError(f"确认记录文件不存在: {cf_file}")

        cv_events = self.data_loader.load_critical_values(cv_file)
        cf_events = self.data_loader.load_confirmations(cf_file)

        if not cv_events:
            raise DataLoaderError("危急值数据为空")
        if not cf_events:
            console.print("[yellow]警告: 确认记录数据为空，所有链路将被标记为断链[/yellow]")

        return cv_events, cf_events

    def _output_results(self):
        """输出分析结果"""
        if self.output:
            output_path = Path(self.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)

        if self.output_format in ("cli", "both"):
            self._output_cli()

        if self.output_format in ("html", "both"):
            self._output_html()

    def _output_cli(self):
        """输出 CLI 结果"""
        self.cli_formatter.print_header(
            "危急值链路追踪报告",
            f"分析时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        )

        # 整体统计
        self.cli_formatter.print_overall_statistics(self.overall_stats)

        # 告警信息
        self.cli_formatter.print_alerts(self.breakpoints, max_alerts=20)

        # 科室统计
        self.cli_formatter.print_dept_statistics(self.dept_stats, limit=10)

        # 检验项目统计
        self.cli_formatter.print_test_item_statistics(self.item_stats, limit=10)

        # 时段统计
        self.cli_formatter.print_time_period_statistics(self.period_stats)

        # 链路详情（只显示前10条）
        self.cli_formatter.print_chains_table(self.chains, max_rows=10)

    def _output_html(self):
        """输出 HTML 报告"""
        if self.output:
            html_output = self.output if self.output.endswith(".html") else str(Path(self.output) / "report.html")
        else:
            html_output = str(Path.cwd() / "critical_value_report.html")

        self.html_formatter.generate_report(
            chains=self.chains,
            overall_stats=self.overall_stats,
            dept_stats=self.dept_stats,
            item_stats=self.item_stats,
            period_stats=self.period_stats,
            weekday_stats=self.weekday_stats,
            breakpoints=self.breakpoints,
            output_path=html_output,
            title="危急值链路追踪报告",
        )

        self.cli_formatter.print_success(f"HTML 报告已生成: {html_output}")

    def _print_summary(self):
        """打印统计摘要"""
        if not self.overall_stats:
            return

        console.print()
        console.print("[bold cyan]统计摘要[/bold cyan]")
        console.print(f"  总危急值数: {self.overall_stats.total_count}")
        console.print(f"  确认率: {self.overall_stats.confirmation_rate:.1%}")
        console.print(f"  平均响应时长: {self.overall_stats.avg_response_time:.1f}分钟" if self.overall_stats.avg_response_time else "  平均响应时长: N/A")
        console.print(f"  断链数: {self.overall_stats.broken_count}")
        console.print(f"  超时数: {self.overall_stats.timeout_count}")


def run_analysis(
    data_dir: str = None,
    cv_file: str = None,
    cf_file: str = None,
    output: str = None,
    output_format: str = "cli",
    dept_filter: str = None,
    threshold_config: ThresholdConfig = None,
    verbose: bool = False,
    log_level: str = "INFO",
) -> bool:
    """
    执行危急值链路分析

    Args:
        data_dir: 数据目录路径
        cv_file: 危急值数据文件路径
        cf_file: 确认记录数据文件路径
        output: 输出路径
        output_format: 输出格式 (cli/html/both)
        dept_filter: 科室过滤
        threshold_config: 阈值配置
        verbose: 是否详细模式
        log_level: 日志级别 (DEBUG/INFO/WARNING/ERROR)

    Returns:
        是否成功
    """
    # 初始化日志
    init_logger(log_level=log_level)

    runner = MainRunner(
        data_dir=data_dir,
        cv_file=cv_file,
        cf_file=cf_file,
        output=output,
        output_format=output_format,
        dept_filter=dept_filter,
        threshold_config=threshold_config,
        verbose=verbose,
    )
    return runner.run()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="危急值链路追踪器 - 提取检验系统危急值推送日志和HIS确认时间戳，构建完整链路图"
    )
    parser.add_argument(
        "--data-dir", "-d",
        default="./data/sample",
        help="数据目录路径"
    )
    parser.add_argument(
        "--cv-file",
        help="危急值数据文件路径"
    )
    parser.add_argument(
        "--cf-file",
        help="确认记录数据文件路径"
    )
    parser.add_argument(
        "--output", "-o",
        help="输出路径"
    )
    parser.add_argument(
        "--format", "-f",
        choices=["cli", "html", "both"],
        default="cli",
        help="输出格式"
    )
    parser.add_argument(
        "--dept", "-D",
        help="按科室名称过滤"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="详细输出模式"
    )
    parser.add_argument(
        "--log-level",
        "-l",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="日志级别 (DEBUG/INFO/WARNING/ERROR)"
    )

    args = parser.parse_args()

    success = run_analysis(
        data_dir=args.data_dir,
        cv_file=args.cv_file,
        cf_file=args.cf_file,
        output=args.output,
        output_format=args.format,
        dept_filter=args.dept,
        verbose=args.verbose,
        log_level=args.log_level,
    )

    sys.exit(0 if success else 1)