"""
CLI 输出格式化器
用 rich 库格式化链路表格、统计图表、警告信息
支持颜色区分危急程度，支持紧凑模式和详细模式切换
"""

from datetime import datetime
from typing import List, Optional, Dict, Any

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.box import SIMPLE as SIMPLE_BOX
from rich.align import Align
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from ..models import (
    ChainLink,
    ChainStatus,
    SeverityLevel,
)
from ..statistics import (
    OverallStatistics,
    DeptStatistics,
    TestItemStatistics,
    TimePeriodStatistics,
    WeekdayStatistics,
    StatisticsAnalyzer,
)
from ..breakpoint_detector import Breakpoint, TimePeriod


# 使用 rich 内置的表格样式
from rich.box import SIMPLE as SIMPLE_BOX


class CLIFormatter:
    """
    CLI 格式化器
    提供多种输出格式：链路表格、统计信息、告警信息
    支持紧凑模式和详细模式
    """

    # 严重程度颜色映射
    SEVERITY_COLORS = {
        SeverityLevel.NORMAL: "green",
        SeverityLevel.WARNING: "yellow",
        SeverityLevel.SERIOUS: "orange1",
        SeverityLevel.CRITICAL: "red bold",
    }

    # 状态颜色映射
    STATUS_COLORS = {
        ChainStatus.PENDING: "red",
        ChainStatus.NOTIFIED: "yellow",
        ChainStatus.ACKNOWLEDGED: "blue",
        ChainStatus.HANDLED: "green",
    }

    def __init__(self, verbose: bool = False, console: Optional[Console] = None):
        """
        初始化 CLI 格式化器

        Args:
            verbose: 是否详细模式
            console: Rich Console 对象（可选）
        """
        self.verbose = verbose
        self.console = console or Console()

    def print_header(self, title: str, subtitle: Optional[str] = None):
        """
        打印报告标题

        Args:
            title: 主标题
            subtitle: 副标题（可选）
        """
        if subtitle:
            self.console.print(Panel(
                f"[bold cyan]{title}[/bold cyan]\n[dim]{subtitle}[/dim]",
                box=SIMPLE_BOX,
                style="cyan"
            ))
        else:
            self.console.print(Panel(
                f"[bold cyan]{title}[/bold cyan]",
                box=SIMPLE_BOX,
                style="cyan"
            ))
        self.console.print()

    def print_chains_table(
        self,
        chains: List[ChainLink],
        max_rows: Optional[int] = None,
        show_broken_only: bool = False,
    ):
        """
        打印链路表格

        Args:
            chains: 链路列表
            max_rows: 最大显示行数（None 显示全部）
            show_broken_only: 是否只显示断链
        """
        # 过滤数据
        display_chains = chains
        if show_broken_only:
            display_chains = [c for c in chains if c.is_broken()]

        if max_rows and len(display_chains) > max_rows:
            display_chains = display_chains[:max_rows]
            overflow = len(chains) - max_rows
            self.console.print(f"[dim]... 还有 {overflow} 条记录未显示[/dim]")
            self.console.print()

        if not display_chains:
            self.console.print("[yellow]没有可显示的链路数据[/yellow]")
            return

        # 创建表格
        table = Table(
            title="危急值链路详情",
            box=SIMPLE_BOX,
            show_header=True,
            header_style="bold cyan",
            expand=False,
        )

        # 添加列
        table.add_column("状态", style="bold", width=12)
        table.add_column("科室", width=10)
        table.add_column("患者", width=10)
        table.add_column("检验项目", width=12)
        table.add_column("危急值", width=10)
        table.add_column("发出时间", width=16)
        table.add_column("确认时间", width=16)
        table.add_column("总时长", width=8)

        if self.verbose:
            table.add_column("确认人", width=10)
            table.add_column("确认方式", width=10)
            table.add_column("严重程度", width=10)

        # 添加数据行
        for chain in display_chains:
            row = self._build_chain_row(chain)
            table.add_row(*row)

        self.console.print(table)
        self.console.print()

    def _build_chain_row(self, chain: ChainLink) -> List[str]:
        """构建链路表格行"""
        status_style = self.STATUS_COLORS.get(chain.status, "white")
        severity_style = self.SEVERITY_COLORS.get(chain.severity, "white")

        status_text = f"[{status_style}]{chain.status.value}[/{status_style}]"

        dept = chain.dept or "未知"
        patient = chain.patient_name or chain.patient_id or "未知"
        test_item = chain.test_item or "未知"
        critical_value = chain.critical_value or "未知"

        report_time = chain.report_time.strftime("%m-%d %H:%M") if chain.report_time else "N/A"
        confirm_time = chain.confirm_time.strftime("%m-%d %H:%M") if chain.confirm_time else "未确认"

        total_time = f"{chain.total_time:.0f}min" if chain.total_time else "N/A"

        if self.verbose:
            confirmer = chain.confirmer or "N/A"
            confirm_method = chain.confirm_method or "N/A"
            severity_text = f"[{severity_style}]{chain.severity.value}[/{severity_style}]"
            return [
                status_text,
                dept,
                patient,
                test_item,
                critical_value,
                report_time,
                confirm_time,
                total_time,
                confirmer,
                confirm_method,
                severity_text,
            ]
        else:
            return [
                status_text,
                dept,
                patient,
                test_item,
                critical_value,
                report_time,
                confirm_time,
                total_time,
            ]

    def print_overall_statistics(self, stats: OverallStatistics):
        """
        打印整体统计信息

        Args:
            stats: 整体统计结果
        """
        self.console.print("[bold cyan]整体统计概览[/bold cyan]")
        self.console.print("─" * 50)

        # 基本指标
        metrics = [
            ("总危急值数", str(stats.total_count)),
            ("已确认数", str(stats.confirmed_count)),
            ("断链数", str(stats.broken_count)),
            ("确认率", f"{stats.confirmation_rate:.1%}"),
            ("平均响应时长", f"{stats.avg_response_time:.1f}分钟" if stats.avg_response_time else "N/A"),
            ("超时数", str(stats.timeout_count)),
            ("超时率", f"{stats.timeout_rate:.1%}"),
        ]

        for key, value in metrics:
            self.console.print(f"  {key}: [bold]{value}[/bold]")

        if self.verbose:
            self.console.print()
            self.console.print("[bold cyan]严重程度分布[/bold cyan]")
            self.console.print("─" * 50)
            severity_items = [
                ("正常", stats.normal_count, "green"),
                ("警告", stats.warning_count, "yellow"),
                ("严重", stats.serious_count, "orange1"),
                ("危急", stats.critical_count, "red bold"),
            ]
            for name, count, color in severity_items:
                self.console.print(f"  {name}: [{color}]{count}[/{color}]")

            self.console.print()
            self.console.print("[bold cyan]状态分布[/bold cyan]")
            self.console.print("─" * 50)
            status_items = [
                ("待通知", stats.pending_count),
                ("已通知", stats.notified_count),
                ("已确认", stats.acknowledged_count),
                ("已处理", stats.handled_count),
            ]
            for name, count in status_items:
                self.console.print(f"  {name}: {count}")

        self.console.print()

    def print_dept_statistics(self, dept_stats: List[DeptStatistics], limit: int = 10):
        """
        打印科室统计信息

        Args:
            dept_stats: 科室统计列表
            limit: 显示条数限制
        """
        if not dept_stats:
            self.console.print("[yellow]没有科室统计数据[/yellow]")
            return

        # 取前 N 个问题科室（确认率最低的）
        display_stats = dept_stats[:limit]

        table = Table(
            title=f"科室统计（显示前 {len(display_stats)} 个问题科室）",
            box=SIMPLE_BOX,
            show_header=True,
            header_style="bold cyan",
        )

        table.add_column("科室", style="bold", width=12)
        table.add_column("总数", justify="right", width=6)
        table.add_column("确认数", justify="right", width=6)
        table.add_column("断链", justify="right", width=6, style="red")
        table.add_column("确认率", justify="right", width=8)
        table.add_column("平均时长", justify="right", width=10)
        table.add_column("超时", justify="right", width=6, style="yellow")
        table.add_column("超时率", justify="right", width=8)

        if self.verbose:
            table.add_column("上午", justify="right", width=6)
            table.add_column("下午", justify="right", width=6)
            table.add_column("夜班", justify="right", width=6)

        for ds in display_stats:
            rate_color = self._get_rate_color(ds.confirmation_rate)
            rate_text = f"[{rate_color}]{ds.confirmation_rate:.1%}[/{rate_color}]"

            avg_time = f"{ds.avg_response_time:.0f}min" if ds.avg_response_time else "N/A"
            timeout_rate = f"{ds.timeout_rate:.1%}"

            if self.verbose:
                table.add_row(
                    ds.dept,
                    str(ds.total_count),
                    str(ds.confirmed_count),
                    str(ds.broken_count),
                    rate_text,
                    avg_time,
                    str(ds.timeout_count),
                    timeout_rate,
                    str(ds.morning_count),
                    str(ds.afternoon_count),
                    str(ds.night_count),
                )
            else:
                table.add_row(
                    ds.dept,
                    str(ds.total_count),
                    str(ds.confirmed_count),
                    str(ds.broken_count),
                    rate_text,
                    avg_time,
                    str(ds.timeout_count),
                    timeout_rate,
                )

        self.console.print(table)
        self.console.print()

    def print_test_item_statistics(self, item_stats: List[TestItemStatistics], limit: int = 10):
        """
        打印检验项目统计信息

        Args:
            item_stats: 检验项目统计列表
            limit: 显示条数限制
        """
        if not item_stats:
            self.console.print("[yellow]没有检验项目统计数据[/yellow]")
            return

        display_stats = item_stats[:limit]

        table = Table(
            title=f"检验项目统计（显示前 {len(display_stats)} 个问题项目）",
            box=SIMPLE_BOX,
            show_header=True,
            header_style="bold cyan",
        )

        table.add_column("检验项目", style="bold", width=15)
        table.add_column("总数", justify="right", width=6)
        table.add_column("确认数", justify="right", width=6)
        table.add_column("断链", justify="right", width=6, style="red")
        table.add_column("确认率", justify="right", width=8)
        table.add_column("平均时长", justify="right", width=10)
        table.add_column("超时率", justify="right", width=8)

        for ts in display_stats:
            rate_color = self._get_rate_color(ts.confirmation_rate)
            rate_text = f"[{rate_color}]{ts.confirmation_rate:.1%}[/{rate_color}]"
            avg_time = f"{ts.avg_response_time:.0f}min" if ts.avg_response_time else "N/A"

            table.add_row(
                ts.test_item,
                str(ts.total_count),
                str(ts.confirmed_count),
                str(ts.broken_count),
                rate_text,
                avg_time,
                f"{ts.timeout_rate:.1%}",
            )

        self.console.print(table)
        self.console.print()

    def print_time_period_statistics(self, period_stats: List[TimePeriodStatistics]):
        """
        打印时段统计信息

        Args:
            period_stats: 时段统计列表
        """
        if not period_stats:
            self.console.print("[yellow]没有时段统计数据[/yellow]")
            return

        table = Table(
            title="时段统计",
            box=SIMPLE_BOX,
            show_header=True,
            header_style="bold cyan",
        )

        table.add_column("时段", style="bold", width=16)
        table.add_column("总数", justify="right", width=8)
        table.add_column("确认数", justify="right", width=8)
        table.add_column("断链", justify="right", width=8, style="red")
        table.add_column("确认率", justify="right", width=10)
        table.add_column("平均时长", justify="right", width=10)
        table.add_column("超时率", justify="right", width=10)

        for ps in period_stats:
            rate_color = self._get_rate_color(ps.confirmation_rate)
            rate_text = f"[{rate_color}]{ps.confirmation_rate:.1%}[/{rate_color}]"
            avg_time = f"{ps.avg_response_time:.0f}min" if ps.avg_response_time else "N/A"

            table.add_row(
                ps.period_name,
                str(ps.total_count),
                str(ps.confirmed_count),
                str(ps.broken_count),
                rate_text,
                avg_time,
                f"{ps.timeout_rate:.1%}",
            )

        self.console.print(table)
        self.console.print()

    def print_alerts(
        self,
        breakpoints: List[Breakpoint],
        max_alerts: int = 20,
    ):
        """
        打印告警信息

        Args:
            breakpoints: 断点列表
            max_alerts: 最大显示告警数
        """
        if not breakpoints:
            self.console.print("[green]✓ 未发现超时告警[/green]")
            self.console.print()
            return

        self.console.print(f"[bold yellow]⚠ 发现 {len(breakpoints)} 个告警[/bold yellow]")
        self.console.print()

        display_breakpoints = breakpoints[:max_alerts]
        if len(breakpoints) > max_alerts:
            self.console.print(f"[dim]... 还有 {len(breakpoints) - max_alerts} 个告警未显示[/dim]")

        # 按严重程度分组显示
        by_severity: Dict[SeverityLevel, List[Breakpoint]] = {}
        for bp in display_breakpoints:
            if bp.severity not in by_severity:
                by_severity[bp.severity] = []
            by_severity[bp.severity].append(bp)

        # 按严重程度排序（从高到低）
        severity_order = [
            SeverityLevel.CRITICAL,
            SeverityLevel.SERIOUS,
            SeverityLevel.WARNING,
            SeverityLevel.NORMAL,
        ]

        for severity in severity_order:
            if severity not in by_severity:
                continue

            bps = by_severity[severity]
            color = self.SEVERITY_COLORS[severity]
            severity_name = {
                SeverityLevel.CRITICAL: "危急",
                SeverityLevel.SERIOUS: "严重",
                SeverityLevel.WARNING: "警告",
                SeverityLevel.NORMAL: "正常",
            }.get(severity, severity.value)

            self.console.print(f"[{color} bold]【{severity_name}】({len(bps)} 个)[/{color} bold]")
            for bp in bps:
                self._print_single_breakpoint(bp)

            self.console.print()

    def _print_single_breakpoint(self, bp: Breakpoint):
        """打印单个断点信息"""
        color = self.SEVERITY_COLORS.get(bp.severity, "white")

        # 类型名称
        type_name = {
            "NOTIFIED_TIMEOUT": "通知超时",
            "ACKNOWLEDGED_TIMEOUT": "确认超时",
            "HANDLED_TIMEOUT": "处理超时",
            "BROKEN_CHAIN": "断链",
            "TOTAL_TIMEOUT": "总时长超时",
        }.get(bp.breakpoint_type.value, bp.breakpoint_type.value)

        # 时段名称
        period_name = {
            "MORNING": "上午",
            "AFTERNOON": "下午",
            "NIGHT": "夜班",
            "HOLIDAY": "假日",
        }.get(bp.time_period.value, bp.time_period.value)

        if bp.breakpoint_type.value == "BROKEN_CHAIN":
            self.console.print(
                f"  [{color}]• {bp.chain.dept}/{bp.chain.test_item}[/{color}] "
                f"患者: {bp.chain.patient_name or bp.chain.patient_id} "
                f"[red]断链[/red] "
                f"({period_name} {bp.chain.report_time.strftime('%m-%d %H:%M')})"
            )
        else:
            self.console.print(
                f"  [{color}]• {bp.chain.dept}/{bp.chain.test_item}[/{color}] "
                f"患者: {bp.chain.patient_name or bp.chain.patient_id} "
                f"{type_name}: 期望{bp.expected_time:.0f}min, 实际{bp.actual_time:.0f}min, "
                f"超时{bp.overtime:.0f}min "
                f"({period_name})"
            )

    def print_breakpoint_summary(self, stats: Dict[str, Any]):
        """
        打印断点统计摘要

        Args:
            stats: 断点统计字典
        """
        self.console.print("[bold cyan]断点统计摘要[/bold cyan]")
        self.console.print("─" * 50)

        self.console.print(f"  总断点数: [bold]{stats.get('total_breakpoints', 0)}[/bold]")

        if self.verbose:
            # 按类型统计
            by_type = stats.get("by_type", {})
            if by_type:
                self.console.print()
                self.console.print("  [bold]按类型:[/bold]")
                for bp_type, count in by_type.items():
                    type_name = {
                        "NOTIFIED_TIMEOUT": "通知超时",
                        "ACKNOWLEDGED_TIMEOUT": "确认超时",
                        "HANDLED_TIMEOUT": "处理超时",
                        "BROKEN_CHAIN": "断链",
                        "TOTAL_TIMEOUT": "总时长超时",
                    }.get(bp_type, bp_type)
                    self.console.print(f"    {type_name}: {count}")

            # 按科室统计
            by_dept = stats.get("by_dept", {})
            if by_dept:
                self.console.print()
                self.console.print("  [bold]按科室:[/bold]")
                for dept, count in sorted(by_dept.items(), key=lambda x: -x[1])[:5]:
                    self.console.print(f"    {dept}: {count}")

        self.console.print()

    def print_summary_table(self, rows: List[List]):
        """
        打印汇总表格（文本模式）

        Args:
            rows: 表格数据（二维列表）
        """
        for row in rows:
            if not row:
                self.console.print()
                continue

            # 检测是否为标题行
            if len(row) == 1:
                self.console.print(f"\n[bold cyan]{row[0]}[/bold cyan]")
                continue

            # 检测是否为表头
            if row[0] in ["指标", "科室", "检验项目", "时段"]:
                self.console.print("  " + " | ".join(f"[bold]{cell:<10}[/bold]" for cell in row))
                self.console.print("  " + "-" * (12 * len(row)))
                continue

            # 数据行
            formatted = []
            for cell in row:
                # 尝试解析百分比和数字
                if isinstance(cell, str):
                    if "%" in cell:
                        formatted.append(f"{cell:>10}")
                    elif cell.isdigit():
                        formatted.append(f"{cell:>10}")
                    else:
                        formatted.append(f"{cell:<10}")
                else:
                    formatted.append(f"{str(cell):<10}")

            self.console.print("  " + " | ".join(formatted))

        self.console.print()

    def print_progress(self, message: str):
        """打印进度信息"""
        if not self.verbose:
            return
        self.console.print(f"[dim]{message}[/dim]")

    def print_error(self, message: str):
        """打印错误信息"""
        self.console.print(f"[bold red]✗ {message}[/bold red]")

    def print_success(self, message: str):
        """打印成功信息"""
        self.console.print(f"[bold green]✓ {message}[/bold green]")

    def print_info(self, message: str):
        """打印普通信息"""
        self.console.print(message)

    def _get_rate_color(self, rate: float) -> str:
        """根据确认率获取颜色"""
        if rate >= 0.95:
            return "green"
        elif rate >= 0.80:
            return "cyan"
        elif rate >= 0.60:
            return "yellow"
        else:
            return "red"

    def print_comparison(self, current: float, previous: float, metric_name: str):
        """
        打印同比环比对比

        Args:
            current: 本期值
            previous: 上期值
            metric_name: 指标名称
        """
        if previous == 0:
            change_rate = 0.0
        else:
            change_rate = ((current - previous) / previous) * 100

        if change_rate > 0.001:
            trend = "[green]↑[/green]"
            trend_text = "上升"
        elif change_rate < -0.001:
            trend = "[red]↓[/red]"
            trend_text = "下降"
        else:
            trend = "[dim]→[/dim]"
            trend_text = "持平"

        self.console.print(
            f"  {metric_name}: [bold]{current:.2f}[/bold] "
            f"(上期: {previous:.2f}, {trend} {trend_text} {abs(change_rate):.1f}%)"
        )


def format_duration(minutes: float) -> str:
    """
    格式化时长

    Args:
        minutes: 分钟数

    Returns:
        格式化后的字符串
    """
    if minutes is None:
        return "N/A"

    if minutes < 60:
        return f"{minutes:.0f}分钟"
    else:
        hours = minutes // 60
        mins = minutes % 60
        return f"{int(hours)}小时{int(mins)}分钟"


def format_timestamp(dt: datetime) -> str:
    """
    格式化时间戳

    Args:
        dt: datetime 对象

    Returns:
        格式化后的字符串
    """
    if dt is None:
        return "N/A"
    return dt.strftime("%Y-%m-%d %H:%M:%S")
