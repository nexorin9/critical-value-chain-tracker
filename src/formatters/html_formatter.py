"""
HTML 报告生成器
用 Jinja2 模板生成可视化报告页面
包含链路时间轴可视化（SVG）、科室确认率热力图、时段分布柱状图
支持手机端查看（响应式布局）
"""

import os
from datetime import datetime
from typing import List, Dict, Optional, Any
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from ..models import ChainLink, ChainStatus, SeverityLevel
from ..statistics import (
    OverallStatistics,
    DeptStatistics,
    TestItemStatistics,
    TimePeriodStatistics,
    WeekdayStatistics,
    StatisticsAnalyzer,
)
from ..breakpoint_detector import Breakpoint, TimePeriod


class HTMLFormatter:
    """
    HTML 报告格式化器
    生成包含图表和可视化元素的 HTML 报告
    """

    # 严重程度颜色映射（用于 SVG 和 CSS）
    SEVERITY_COLORS = {
        SeverityLevel.NORMAL: "#28a745",     # 绿色
        SeverityLevel.WARNING: "#ffc107",     # 黄色
        SeverityLevel.SERIOUS: "#fd7e14",    # 橙色
        SeverityLevel.CRITICAL: "#dc3545",   # 红色
    }

    # 状态颜色映射
    STATUS_COLORS = {
        ChainStatus.PENDING: "#dc3545",       # 红色
        ChainStatus.NOTIFIED: "#ffc107",      # 黄色
        ChainStatus.ACKNOWLEDGED: "#17a2b8", # 蓝色
        ChainStatus.HANDLED: "#28a745",      # 绿色
    }

    # 时段颜色映射
    TIME_PERIOD_COLORS = {
        "MORNING": "#0d6efd",      # 蓝色 - 上午
        "AFTERNOON": "#6610f2",    # 紫色 - 下午
        "NIGHT": "#343a40",        # 深灰 - 夜班
        "HOLIDAY": "#e64980",      # 粉色 - 假日
    }

    def __init__(self, template_dir: Optional[str] = None):
        """
        初始化 HTML 格式化器

        Args:
            template_dir: 模板目录路径，默认为 templates/
        """
        if template_dir is None:
            # 默认使用项目根目录下的 templates
            template_dir = Path(__file__).parent.parent.parent / "templates"

        self.template_dir = str(template_dir)
        self.env = Environment(
            loader=FileSystemLoader(self.template_dir),
            autoescape=select_autoescape(['html', 'xml'])
        )

    def generate_report(
        self,
        chains: List[ChainLink],
        overall_stats: OverallStatistics,
        dept_stats: List[DeptStatistics],
        item_stats: List[TestItemStatistics],
        period_stats: List[TimePeriodStatistics],
        weekday_stats: List[WeekdayStatistics],
        breakpoints: List[Breakpoint],
        output_path: str,
        title: str = "危急值链路追踪报告",
        subtitle: Optional[str] = None,
    ) -> str:
        """
        生成完整 HTML 报告

        Args:
            chains: 链路列表
            overall_stats: 整体统计结果
            dept_stats: 科室统计列表
            item_stats: 检验项目统计列表
            period_stats: 时段统计列表
            weekday_stats: 星期统计列表
            breakpoints: 断点列表
            output_path: 输出文件路径
            title: 报告标题
            subtitle: 报告副标题

        Returns:
            生成的 HTML 文件路径
        """
        # 准备报告数据
        context = self._build_context(
            chains=chains,
            overall_stats=overall_stats,
            dept_stats=dept_stats,
            item_stats=item_stats,
            period_stats=period_stats,
            weekday_stats=weekday_stats,
            breakpoints=breakpoints,
            title=title,
            subtitle=subtitle,
        )

        # 渲染模板
        template = self.env.get_template("report.html")
        html_content = template.render(**context)

        # 写入文件
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return output_path

    def _build_context(
        self,
        chains: List[ChainLink],
        overall_stats: OverallStatistics,
        dept_stats: List[DeptStatistics],
        item_stats: List[TestItemStatistics],
        period_stats: List[TimePeriodStatistics],
        weekday_stats: List[WeekdayStatistics],
        breakpoints: List[Breakpoint],
        title: str,
        subtitle: Optional[str],
    ) -> Dict[str, Any]:
        """构建模板上下文数据"""
        # 生成 SVG 图表
        timeline_svg = self._generate_timeline_svg(chains[:50])  # 限制显示数量
        heatmap_svg = self._generate_heatmap_svg(dept_stats)
        period_bar_svg = self._generate_period_bar_svg(period_stats)
        weekday_bar_svg = self._generate_weekday_bar_svg(weekday_stats)
        severity_pie_svg = self._generate_severity_pie_svg(overall_stats)
        status_pie_svg = self._generate_status_pie_svg(overall_stats)

        # 处理断链列表（转换为可序列化的字典）
        broken_chains_data = []
        for chain in chains[:100]:  # 限制数量
            if chain.is_broken():
                broken_chains_data.append(self._chain_to_dict(chain))

        return {
            # 基本信息
            "title": title,
            "subtitle": subtitle or self._generate_subtitle(),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

            # SVG 图表（标记为安全 HTML，避免被 Jinja2 自动转义）
            "timeline_svg": Markup(timeline_svg),
            "heatmap_svg": Markup(heatmap_svg),
            "period_bar_svg": Markup(period_bar_svg),
            "weekday_bar_svg": Markup(weekday_bar_svg),
            "severity_pie_svg": Markup(severity_pie_svg),
            "status_pie_svg": Markup(status_pie_svg),

            # 统计数据
            "overall_stats": self._overall_stats_to_dict(overall_stats),
            "dept_stats": [self._dept_stats_to_dict(ds) for ds in dept_stats[:15]],
            "item_stats": [self._item_stats_to_dict(is_) for is_ in item_stats[:15]],
            "period_stats": [self._period_stats_to_dict(ps) for ps in period_stats],
            "weekday_stats": [self._weekday_stats_to_dict(ws) for ws in weekday_stats],

            # 断链数据
            "broken_chains": broken_chains_data,
            "broken_count": len(broken_chains_data),

            # 告警数据
            "breakpoints": [self._breakpoint_to_dict(bp) for bp in breakpoints[:50]],
            "breakpoint_count": len(breakpoints),

            # 颜色映射（供模板使用）
            "severity_colors": self.SEVERITY_COLORS,
            "status_colors": self.STATUS_COLORS,
            "time_period_colors": self.TIME_PERIOD_COLORS,

            # 辅助函数
            "format_rate": self._format_rate,
            "format_duration": self._format_duration,
            "format_time": self._format_time,
            "get_rate_color": self._get_rate_color,
            "get_severity_label": self._get_severity_label,
            "get_status_label": self._get_status_label,
            "get_time_period_label": self._get_time_period_label,
        }

    def _generate_subtitle(self) -> str:
        """生成默认副标题"""
        return f"报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}"

    def _generate_timeline_svg(self, chains: List[ChainLink]) -> str:
        """
        生成链路时间轴 SVG

        Args:
            chains: 链路列表（限制数量）

        Returns:
            SVG 字符串
        """
        if not chains:
            return self._empty_svg("暂无链路数据")

        try:
            # 计算时间范围
            min_time = min(c.report_time for c in chains if c.report_time is not None)
            max_time = max(
                c.confirm_time if c.confirm_time else c.report_time
                for c in chains
                if c.report_time is not None
            )
            time_range = (max_time - min_time).total_seconds() / 60  # 分钟
            if time_range == 0:
                time_range = 60  # 默认最小范围

            min_ts = min_time.timestamp()
            max_ts = max_time.timestamp()
            ts_range = max_ts - min_ts + 1
        except (ValueError, TypeError, AttributeError):
            return self._empty_svg("时间数据解析失败")

        # SVG 尺寸
        width = 900
        height = 40 + len(chains) * 28
        row_height = 28
        header_height = 40

        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" class="timeline-svg">',
            f'  <defs>',
            f'    <linearGradient id="timeline-gradient" x1="0%" y1="0%" x2="100%" y2="0%">',
            f'      <stop offset="0%" style="stop-color:#17a2b8"/>',
            f'      <stop offset="100%" style="stop-color:#28a745"/>',
            f'    </linearGradient>',
            f'  </defs>',
        ]

        # 标题
        svg_lines.append(
            f'  <text x="{width//2}" y="20" text-anchor="middle" '
            f'font-size="12" font-weight="bold" fill="#333">'
            f'危急值链路时间轴（最近 {len(chains)} 条）'
            f'</text>'
        )

        # 时间轴基准线
        svg_lines.append(
            f'  <line x1="80" y1="{header_height}" '
            f'x2="{width-20}" y2="{header_height}" '
            f'stroke="#ddd" stroke-width="2"/>'
        )

        # 时间刻度（5个点）
        for i in range(5):
            try:
                x = 80 + (width - 100) * i / 4
                time_point = min_ts + ts_range * i / 4
                time_str = datetime.fromtimestamp(time_point).strftime("%H:%M")
                svg_lines.append(
                    f'  <text x="{x}" y="{header_height + 15}" '
                    f'text-anchor="middle" font-size="9" fill="#666">{time_str}</text>'
                )
                svg_lines.append(
                    f'  <line x1="{x}" y1="{header_height-3}" '
                    f'x2="{x}" y2="{header_height+3}" stroke="#999"/>'
                )
            except (ValueError, TypeError, ZeroDivisionError):
                continue

        # 绘制每个链路
        for idx, chain in enumerate(chains):
            try:
                y = header_height + 20 + idx * row_height

                # 计算时间位置
                if chain.report_time is None:
                    continue
                start_ts = chain.report_time.timestamp()
                end_ts = (chain.confirm_time.timestamp() if chain.confirm_time
                          else chain.report_time.timestamp() + 30 * 60)  # 默认30分钟

                start_x = 80 + (width - 100) * (start_ts - min_ts) / ts_range
                end_x = 80 + (width - 100) * (end_ts - min_ts) / ts_range

                # 颜色
                color = self.SEVERITY_COLORS.get(chain.severity, "#999") if chain.severity else "#999"
                is_broken = chain.is_broken()

                # 链路线条
                if is_broken:
                    svg_lines.append(
                        f'  <line x1="{start_x}" y1="{y}" '
                        f'x2="{width-20}" y2="{y}" '
                        f'stroke="#dc3545" stroke-width="4" stroke-dasharray="4,2" opacity="0.7"/>'
                    )
                    # 断链标记
                    svg_lines.append(
                        f'  <text x="{width-15}" y="{y+4}" '
                        f'font-size="10" fill="#dc3545">断</text>'
                    )
                else:
                    svg_lines.append(
                        f'  <line x1="{start_x}" y1="{y}" '
                        f'x2="{end_x}" y2="{y}" '
                        f'stroke="{color}" stroke-width="4" opacity="0.8"/>'
                    )
                    # 完成标记
                    svg_lines.append(
                        f'  <circle cx="{end_x}" cy="{y}" r="4" fill="{color}"/>'
                    )

                # 起点标记
                svg_lines.append(
                    f'  <circle cx="{start_x}" cy="{y}" r="5" fill="#17a2b8"/>'
                )

                # 标签
                label = f'{str(chain.dept or "")[:4]}/{str(chain.test_item or "")[:4]}'
                svg_lines.append(
                    f'  <text x="5" y="{y+4}" '
                    f'font-size="9" fill="#333">{label}</text>'
                )
            except (ValueError, TypeError, AttributeError):
                continue

        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _generate_heatmap_svg(self, dept_stats: List[DeptStatistics]) -> str:
        """
        生成科室确认率热力图 SVG

        Args:
            dept_stats: 科室统计列表

        Returns:
            SVG 字符串
        """
        if not dept_stats:
            return self._empty_svg("暂无科室数据")

        # 限制显示数量
        display_stats = dept_stats[:12]

        # SVG 尺寸
        cell_width = 70
        cell_height = 30
        label_width = 100
        width = label_width + (cell_width + 5) * 5 + 20
        height = 50 + len(display_stats) * cell_height + 20

        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" class="heatmap-svg">',
            f'  <defs>',
            f'    <linearGradient id="heat-gradient" x1="0%" y1="0%" x2="100%" y2="0%">',
            f'      <stop offset="0%" style="stop-color:#dc3545"/>',
            f'      <stop offset="50%" style="stop-color:#ffc107"/>',
            f'      <stop offset="100%" style="stop-color:#28a745"/>',
            f'    </linearGradient>',
            f'  </defs>',
        ]

        # 标题
        svg_lines.append(
            f'  <text x="{width//2}" y="20" text-anchor="middle" '
            f'font-size="12" font-weight="bold" fill="#333">科室确认率热力图</text>'
        )

        # 列标签
        col_labels = ["总数", "确认率", "平均时长", "超时率"]
        for i, label in enumerate(col_labels):
            x = label_width + i * (cell_width + 5) + cell_width // 2
            svg_lines.append(
                f'  <text x="{x}" y="40" text-anchor="middle" '
                f'font-size="10" fill="#666">{label}</text>'
            )

        # 绘制每个科室
        for idx, ds in enumerate(display_stats):
            y = 55 + idx * cell_height

            # 科室名称
            try:
                dept_name = str(ds.dept or "")[:8]
            except (TypeError, AttributeError):
                dept_name = "未知"
            svg_lines.append(
                f'  <text x="5" y="{y + cell_height//2 + 4}" '
                f'font-size="10" fill="#333">{dept_name}</text>'
            )

            # 数值格子
            try:
                rate = ds.confirmation_rate if ds.confirmation_rate is not None else 0
            except (TypeError, AttributeError):
                rate = 0
            try:
                avg_time = ds.avg_response_time if ds.avg_response_time is not None else 0
            except (TypeError, AttributeError):
                avg_time = 0
            try:
                timeout_rate = ds.timeout_rate if ds.timeout_rate is not None else 0
            except (TypeError, AttributeError):
                timeout_rate = 0

            # 确认率格子（颜色根据率变化）
            color = self._get_rate_svg_color(rate)
            svg_lines.append(
                f'  <rect x="{label_width}" y="{y}" '
                f'width="{cell_width}" height="{cell_height-2}" '
                f'fill="{color}" rx="3"/>'
            )
            try:
                rate_str = f"{rate:.0%}"
            except (ValueError, TypeError):
                rate_str = "0%"
            svg_lines.append(
                f'  <text x="{label_width + cell_width//2}" y="{y + cell_height//2 + 4}" '
                f'text-anchor="middle" font-size="10" fill="#fff" font-weight="bold">'
                f'{rate_str}</text>'
            )

            # 总数
            try:
                total_str = str(ds.total_count) if ds.total_count is not None else "0"
            except (TypeError, AttributeError):
                total_str = "0"
            svg_lines.append(
                f'  <text x="{label_width + cell_width + 5 + cell_width//2}" y="{y + cell_height//2 + 4}" '
                f'text-anchor="middle" font-size="10" fill="#333">{total_str}</text>'
            )

            # 平均时长
            try:
                time_color = "#dc3545" if avg_time > 30 else "#ffc107" if avg_time > 15 else "#28a745"
                avg_time_str = f"{avg_time:.0f}min"
            except (ValueError, TypeError):
                time_color = "#28a745"
                avg_time_str = "0min"
            svg_lines.append(
                f'  <text x="{label_width + (cell_width + 5)*2 + cell_width//2}" y="{y + cell_height//2 + 4}" '
                f'text-anchor="middle" font-size="10" fill="{time_color}">'
                f'{avg_time_str}</text>'
            )

            # 超时率
            try:
                timeout_str = f"{timeout_rate:.0%}"
            except (ValueError, TypeError):
                timeout_str = "0%"
            svg_lines.append(
                f'  <text x="{label_width + (cell_width + 5)*3 + cell_width//2}" y="{y + cell_height//2 + 4}" '
                f'text-anchor="middle" font-size="10" fill="#666">{timeout_str}</text>'
            )

        # 图例
        legend_y = height - 15
        svg_lines.append(
            f'  <text x="{label_width}" y="{legend_y}" '
            f'font-size="9" fill="#666">低</text>'
        )
        svg_lines.append(
            f'  <rect x="{label_width + 20}" y="{legend_y - 8}" '
            f'width="100" height="10" fill="url(#heat-gradient)" rx="2"/>'
        )
        svg_lines.append(
            f'  <text x="{label_width + 125}" y="{legend_y}" '
            f'font-size="9" fill="#666">高（确认率）</text>'
        )

        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _generate_period_bar_svg(self, period_stats: List[TimePeriodStatistics]) -> str:
        """
        生成时段分布柱状图 SVG

        Args:
            period_stats: 时段统计列表

        Returns:
            SVG 字符串
        """
        if not period_stats:
            return self._empty_svg("暂无时段数据")

        # SVG 尺寸
        bar_width = 60
        bar_gap = 40
        label_height = 60
        chart_height = 200
        width = len(period_stats) * (bar_width + bar_gap) + bar_gap + 100
        height = chart_height + label_height + 40

        # 计算最大值
        max_count = max(ps.total_count for ps in period_stats) if period_stats else 1

        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" class="bar-svg">',
        ]

        # 标题
        svg_lines.append(
            f'  <text x="{width//2}" y="20" text-anchor="middle" '
            f'font-size="12" font-weight="bold" fill="#333">时段分布统计</text>'
        )

        # Y 轴网格线
        for i in range(5):
            y = chart_height - chart_height * i / 4
            svg_lines.append(
                f'  <line x1="50" y1="{y}" x2="{width-30}" '
                f'stroke="#eee" stroke-dasharray="2,2"/>'
            )
            svg_lines.append(
                f'  <text x="45" y="{y+4}" text-anchor="end" '
                f'font-size="9" fill="#999">{int(max_count * i / 4)}</text>'
            )

        # 绘制柱状图
        for idx, ps in enumerate(period_stats):
            x = bar_gap + idx * (bar_width + bar_gap) + 30
            bar_height = chart_height * ps.total_count / max_count if max_count > 0 else 0

            color = self.TIME_PERIOD_COLORS.get(ps.time_period.value, "#17a2b8")

            # 柱子背景
            svg_lines.append(
                f'  <rect x="{x}" y="{chart_height - bar_height}" '
                f'width="{bar_width}" height="{bar_height}" '
                f'fill="{color}" rx="3" opacity="0.8"/>'
            )

            # 确认率线条
            confirm_height = bar_height * ps.confirmation_rate
            svg_lines.append(
                f'  <rect x="{x}" y="{chart_height - confirm_height}" '
                f'width="{bar_width}" height="{confirm_height}" '
                f'fill="{color}"/>'
            )

            # 数值标签
            svg_lines.append(
                f'  <text x="{x + bar_width//2}" y="{chart_height - bar_height - 5}" '
                f'text-anchor="middle" font-size="10" fill="#333">{ps.total_count}</text>'
            )

            # 时段标签
            period_name = ps.period_name.split(" ")[0]
            svg_lines.append(
                f'  <text x="{x + bar_width//2}" y="{chart_height + 15}" '
                f'text-anchor="middle" font-size="9" fill="#666">{period_name}</text>'
            )

            # 确认率标签
            svg_lines.append(
                f'  <text x="{x + bar_width//2}" y="{chart_height + 28}" '
                f'text-anchor="middle" font-size="8" fill="#28a745">'
                f'确认{ps.confirmation_rate:.0%}</text>'
            )

        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _generate_weekday_bar_svg(self, weekday_stats: List[WeekdayStatistics]) -> str:
        """
        生成星期分布柱状图 SVG

        Args:
            weekday_stats: 星期统计列表

        Returns:
            SVG 字符串
        """
        if not weekday_stats:
            return self._empty_svg("暂无星期数据")

        # SVG 尺寸
        bar_width = 50
        bar_gap = 30
        chart_height = 180
        width = 7 * (bar_width + bar_gap) + 80
        height = chart_height + 80

        max_count = max(ws.total_count for ws in weekday_stats) if weekday_stats else 1

        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" class="bar-svg">',
        ]

        # 标题
        svg_lines.append(
            f'  <text x="{width//2}" y="20" text-anchor="middle" '
            f'font-size="12" font-weight="bold" fill="#333">星期分布统计</text>'
        )

        # Y 轴网格线
        for i in range(5):
            y = chart_height - chart_height * i / 4
            svg_lines.append(
                f'  <line x1="40" y1="{y}" x2="{width-20}" '
                f'stroke="#eee" stroke-dasharray="2,2"/>'
            )
            svg_lines.append(
                f'  <text x="35" y="{y+4}" text-anchor="end" '
                f'font-size="9" fill="#999">{int(max_count * i / 4)}</text>'
            )

        # 绘制柱状图
        colors = ["#0d6efd", "#0d6efd", "#0d6efd", "#0d6efd", "#0d6efd", "#e64980", "#e64980"]
        for idx, ws in enumerate(weekday_stats):
            x = 50 + idx * (bar_width + bar_gap)
            bar_height = chart_height * ws.total_count / max_count if max_count > 0 else 0

            color = colors[idx]

            # 柱子
            svg_lines.append(
                f'  <rect x="{x}" y="{chart_height - bar_height}" '
                f'width="{bar_width}" height="{bar_height}" '
                f'fill="{color}" rx="3" opacity="0.8"/>'
            )

            # 数值
            svg_lines.append(
                f'  <text x="{x + bar_width//2}" y="{chart_height - bar_height - 5}" '
                f'text-anchor="middle" font-size="10" fill="#333">{ws.total_count}</text>'
            )

            # 星期标签
            weekday_short = ws.weekday.replace("星期", "")
            svg_lines.append(
                f'  <text x="{x + bar_width//2}" y="{chart_height + 15}" '
                f'text-anchor="middle" font-size="9" fill="#666">{weekday_short}</text>'
            )

            # 确认率
            svg_lines.append(
                f'  <text x="{x + bar_width//2}" y="{chart_height + 28}" '
                f'text-anchor="middle" font-size="8" fill="#28a745">'
                f'{ws.confirmation_rate:.0%}</text>'
            )

        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _generate_severity_pie_svg(self, stats: OverallStatistics) -> str:
        """
        生成严重程度饼图 SVG

        Args:
            stats: 整体统计

        Returns:
            SVG 字符串
        """
        try:
            total = (stats.normal_count or 0) + (stats.warning_count or 0) + (stats.serious_count or 0) + (stats.critical_count or 0)
        except (TypeError, AttributeError):
            total = 0

        if total == 0:
            return self._empty_svg("暂无数据")

        # SVG 尺寸
        size = 180
        cx, cy = size // 2, size // 2
        radius = 70

        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" class="pie-svg">',
        ]

        # 标题
        svg_lines.append(
            f'  <text x="{size//2}" y="15" text-anchor="middle" '
            f'font-size="11" font-weight="bold" fill="#333">严重程度分布</text>'
        )

        # 计算扇形
        try:
            data = [
                ("正常", stats.normal_count or 0, self.SEVERITY_COLORS.get(SeverityLevel.NORMAL, "#28a745")),
                ("警告", stats.warning_count or 0, self.SEVERITY_COLORS.get(SeverityLevel.WARNING, "#ffc107")),
                ("严重", stats.serious_count or 0, self.SEVERITY_COLORS.get(SeverityLevel.SERIOUS, "#fd7e14")),
                ("危急", stats.critical_count or 0, self.SEVERITY_COLORS.get(SeverityLevel.CRITICAL, "#dc3545")),
            ]
        except (TypeError, AttributeError):
            data = []

        current_angle = -90  # 从顶部开始
        import math
        for label, count, color in data:
            if count == 0:
                continue

            try:
                angle = (count / total) * 360
                end_angle = current_angle + angle
                large_arc = 1 if angle > 180 else 0
                start_rad = math.radians(current_angle)
                end_rad = math.radians(end_angle)

                sx = cx + radius * math.cos(start_rad)
                sy = cy + radius * math.sin(start_rad)
                ex = cx + radius * math.cos(end_rad)
                ey = cy + radius * math.sin(end_rad)

                if angle >= 360:
                    svg_lines.append(
                        f'  <circle cx="{cx}" cy="{cy}" r="{radius}" '
                        f'fill="{color}" opacity="0.8"/>'
                    )
                else:
                    d = f'M {cx} {cy} L {sx} {sy} A {radius} {radius} 0 {large_arc} 1 {ex} {ey} Z'
                    svg_lines.append(f'  <path d="{d}" fill="{color}" opacity="0.8"/>')

                current_angle = end_angle
            except (ValueError, TypeError, ZeroDivisionError):
                continue

        # 中心文字
        svg_lines.append(
            f'  <text x="{cx}" y="{cy - 5}" text-anchor="middle" '
            f'font-size="16" font-weight="bold" fill="#333">{total}</text>'
        )
        svg_lines.append(
            f'  <text x="{cx}" y="{cy + 12}" text-anchor="middle" '
            f'font-size="9" fill="#666">总计</text>'
        )

        # 图例
        legend_y = size - 10
        for i, (label, count, color) in enumerate(data):
            if count == 0:
                continue
            lx = 10 + i * 42
            svg_lines.append(
                f'  <rect x="{lx}" y="{legend_y - 8}" width="10" height="10" '
                f'fill="{color}" rx="2"/>'
            )
            svg_lines.append(
                f'  <text x="{lx + 14}" y="{legend_y}" '
                f'font-size="8" fill="#666">{label}</text>'
            )

        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _generate_status_pie_svg(self, stats: OverallStatistics) -> str:
        """
        生成状态分布饼图 SVG

        Args:
            stats: 整体统计

        Returns:
            SVG 字符串
        """
        try:
            total = ((stats.pending_count or 0) + (stats.notified_count or 0) +
                     (stats.acknowledged_count or 0) + (stats.handled_count or 0))
        except (TypeError, AttributeError):
            total = 0

        if total == 0:
            return self._empty_svg("暂无数据")

        size = 180
        cx, cy = size // 2, size // 2
        radius = 70

        svg_lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" class="pie-svg">',
        ]

        svg_lines.append(
            f'  <text x="{size//2}" y="15" text-anchor="middle" '
            f'font-size="11" font-weight="bold" fill="#333">状态分布</text>'
        )

        try:
            data = [
                ("待通知", stats.pending_count or 0, self.STATUS_COLORS.get(ChainStatus.PENDING, "#dc3545")),
                ("已通知", stats.notified_count or 0, self.STATUS_COLORS.get(ChainStatus.NOTIFIED, "#ffc107")),
                ("已确认", stats.acknowledged_count or 0, self.STATUS_COLORS.get(ChainStatus.ACKNOWLEDGED, "#17a2b8")),
                ("已处理", stats.handled_count or 0, self.STATUS_COLORS.get(ChainStatus.HANDLED, "#28a745")),
            ]
        except (TypeError, AttributeError):
            data = []

        import math
        current_angle = -90
        for label, count, color in data:
            if count == 0:
                continue

            try:
                angle = (count / total) * 360
                end_angle = current_angle + angle
                large_arc = 1 if angle > 180 else 0
                start_rad = math.radians(current_angle)
                end_rad = math.radians(end_angle)

                sx = cx + radius * math.cos(start_rad)
                sy = cy + radius * math.sin(start_rad)
                ex = cx + radius * math.cos(end_rad)
                ey = cy + radius * math.sin(end_rad)

                if angle >= 360:
                    svg_lines.append(
                        f'  <circle cx="{cx}" cy="{cy}" r="{radius}" '
                        f'fill="{color}" opacity="0.8"/>'
                    )
                else:
                    d = f'M {cx} {cy} L {sx} {sy} A {radius} {radius} 0 {large_arc} 1 {ex} {ey} Z'
                    svg_lines.append(f'  <path d="{d}" fill="{color}" opacity="0.8"/>')

                current_angle = end_angle
            except (ValueError, TypeError, ZeroDivisionError):
                continue

        svg_lines.append(
            f'  <text x="{cx}" y="{cy - 5}" text-anchor="middle" '
            f'font-size="16" font-weight="bold" fill="#333">{total}</text>'
        )
        svg_lines.append(
            f'  <text x="{cx}" y="{cy + 12}" text-anchor="middle" '
            f'font-size="9" fill="#666">总计</text>'
        )

        legend_y = size - 10
        for i, (label, count, color) in enumerate(data):
            if count == 0:
                continue
            lx = 10 + i * 42
            svg_lines.append(
                f'  <rect x="{lx}" y="{legend_y - 8}" width="10" height="10" '
                f'fill="{color}" rx="2"/>'
            )
            svg_lines.append(
                f'  <text x="{lx + 14}" y="{legend_y}" '
                f'font-size="8" fill="#666">{label}</text>'
            )

        svg_lines.append('</svg>')
        return '\n'.join(svg_lines)

    def _empty_svg(self, message: str) -> str:
        """生成空白占位 SVG"""
        return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 100">
  <text x="150" y="50" text-anchor="middle" font-size="12" fill="#999">{message}</text>
</svg>'''

    # ==================== 数据转换方法 ====================

    def _chain_to_dict(self, chain: ChainLink) -> Dict:
        """将链路转换为字典"""
        return {
            "patient_id": chain.patient_id,
            "patient_name": chain.patient_name,
            "test_item": chain.test_item,
            "critical_value": chain.critical_value,
            "dept": chain.dept,
            "report_time": chain.report_time.strftime("%Y-%m-%d %H:%M"),
            "confirm_time": chain.confirm_time.strftime("%Y-%m-%d %H:%M") if chain.confirm_time else None,
            "total_time": chain.total_time,
            "status": chain.status.value,
            "severity": chain.severity.value,
        }

    def _overall_stats_to_dict(self, stats: OverallStatistics) -> Dict:
        """将整体统计转换为字典"""
        return {
            "total_count": stats.total_count,
            "confirmed_count": stats.confirmed_count,
            "broken_count": stats.broken_count,
            "confirmation_rate": stats.confirmation_rate,
            "avg_response_time": stats.avg_response_time,
            "timeout_count": stats.timeout_count,
            "timeout_rate": stats.timeout_rate,
            "normal_count": stats.normal_count,
            "warning_count": stats.warning_count,
            "serious_count": stats.serious_count,
            "critical_count": stats.critical_count,
        }

    def _dept_stats_to_dict(self, ds: DeptStatistics) -> Dict:
        """将科室统计转换为字典"""
        return {
            "dept": ds.dept,
            "total_count": ds.total_count,
            "confirmed_count": ds.confirmed_count,
            "broken_count": ds.broken_count,
            "confirmation_rate": ds.confirmation_rate,
            "avg_response_time": ds.avg_response_time,
            "timeout_count": ds.timeout_count,
            "timeout_rate": ds.timeout_rate,
        }

    def _item_stats_to_dict(self, is_: TestItemStatistics) -> Dict:
        """将检验项目统计转换为字典"""
        return {
            "test_item": is_.test_item,
            "total_count": is_.total_count,
            "confirmed_count": is_.confirmed_count,
            "broken_count": is_.broken_count,
            "confirmation_rate": is_.confirmation_rate,
            "avg_response_time": is_.avg_response_time,
            "timeout_rate": is_.timeout_rate,
        }

    def _period_stats_to_dict(self, ps: TimePeriodStatistics) -> Dict:
        """将时段统计转换为字典"""
        return {
            "period_name": ps.period_name,
            "total_count": ps.total_count,
            "confirmed_count": ps.confirmed_count,
            "confirmation_rate": ps.confirmation_rate,
            "avg_response_time": ps.avg_response_time,
            "timeout_rate": ps.timeout_rate,
        }

    def _weekday_stats_to_dict(self, ws: WeekdayStatistics) -> Dict:
        """将星期统计转换为字典"""
        return {
            "weekday": ws.weekday,
            "total_count": ws.total_count,
            "confirmation_rate": ws.confirmation_rate,
            "avg_response_time": ws.avg_response_time,
        }

    def _breakpoint_to_dict(self, bp: Breakpoint) -> Dict:
        """将断点转换为字典"""
        return {
            "type": bp.breakpoint_type.value,
            "severity": bp.severity.value,
            "dept": bp.dept,
            "test_item": bp.test_item,
            "expected_time": bp.expected_time,
            "actual_time": bp.actual_time,
            "overtime": bp.overtime,
            "message": bp.message,
        }

    # ==================== 格式化辅助方法 ====================

    @staticmethod
    def _format_rate(rate: float) -> str:
        """格式化确认率"""
        return f"{rate:.1%}"

    @staticmethod
    def _format_duration(minutes: Optional[float]) -> str:
        """格式化时长"""
        if minutes is None:
            return "N/A"
        if minutes < 60:
            return f"{minutes:.0f}分钟"
        hours = int(minutes // 60)
        mins = int(minutes % 60)
        return f"{hours}小时{mins}分钟"

    @staticmethod
    def _format_time(dt: Optional[datetime]) -> str:
        """格式化时间"""
        if dt is None:
            return "N/A"
        return dt.strftime("%Y-%m-%d %H:%M")

    @staticmethod
    def _get_rate_color(rate: float) -> str:
        """根据确认率获取颜色"""
        if rate >= 0.95:
            return "#28a745"  # 绿色
        elif rate >= 0.80:
            return "#17a2b8"  # 青色
        elif rate >= 0.60:
            return "#ffc107"  # 黄色
        else:
            return "#dc3545"  # 红色

    @staticmethod
    def _get_rate_svg_color(rate: float) -> str:
        """根据确认率获取 SVG 颜色（渐变中间值）"""
        if rate >= 0.95:
            return "#28a745"
        elif rate >= 0.80:
            return "#5bc0de"
        elif rate >= 0.60:
            return "#ffc107"
        else:
            return "#dc3545"

    @staticmethod
    def _get_severity_label(severity: str) -> str:
        """获取严重程度标签"""
        labels = {
            "NORMAL": "正常",
            "WARNING": "警告",
            "SERIOUS": "严重",
            "CRITICAL": "危急",
        }
        return labels.get(severity, severity)

    @staticmethod
    def _get_status_label(status: str) -> str:
        """获取状态标签"""
        labels = {
            "PENDING": "待通知",
            "NOTIFIED": "已通知",
            "ACKNOWLEDGED": "已确认",
            "HANDLED": "已处理",
        }
        return labels.get(status, status)

    @staticmethod
    def _get_time_period_label(period: str) -> str:
        """获取时段标签"""
        labels = {
            "MORNING": "上午",
            "AFTERNOON": "下午",
            "NIGHT": "夜班",
            "HOLIDAY": "假日",
        }
        return labels.get(period, period)