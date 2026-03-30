"""
Excel导出器
将统计汇总导出为Excel格式，供汇报使用
支持多Sheet：整体统计、科室统计、检验项目统计、时段统计、星期统计、断点明细
"""

from datetime import datetime
from pathlib import Path
from typing import List, Optional, Any

import pandas as pd

from ..models import ChainLink, ChainStatus, SeverityLevel
from ..statistics import (
    OverallStatistics,
    DeptStatistics,
    TestItemStatistics,
    TimePeriodStatistics,
    WeekdayStatistics,
)


class ExcelExportError(Exception):
    """Excel导出异常"""
    pass


def _safe_excel_value(value: Any, default: Any = None) -> Any:
    """安全地转换值为Excel可接受的形式"""
    if value is None:
        return default
    try:
        if isinstance(value, (int, float, str, bool)):
            return value
        return str(value)
    except (TypeError, ValueError):
        return default


class ExcelExporter:
    """
    Excel导出器
    将统计分析结果导出为多Sheet的Excel文件
    """

    def export_statistics(
        self,
        output_path: str,
        overall_stats: Optional[OverallStatistics] = None,
        dept_stats: Optional[List[DeptStatistics]] = None,
        item_stats: Optional[List[TestItemStatistics]] = None,
        period_stats: Optional[List[TimePeriodStatistics]] = None,
        weekday_stats: Optional[List[WeekdayStatistics]] = None,
        breakpoints: Optional[List[Any]] = None,
        title: str = "危急值链路追踪统计报告",
    ) -> str:
        """
        导出完整统计报告为Excel

        Args:
            output_path: 输出文件路径
            overall_stats: 整体统计
            dept_stats: 科室统计列表
            item_stats: 检验项目统计列表
            period_stats: 时段统计列表
            weekday_stats: 星期统计列表
            breakpoints: 断点列表
            title: 报告标题

        Returns:
            输出文件路径
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            # 生成时间
            generated_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Sheet 1: 整体概览
            self._write_overall_sheet(writer, overall_stats, title, generated_time)

            # Sheet 2: 科室统计
            self._write_dept_sheet(writer, dept_stats)

            # Sheet 3: 检验项目统计
            self._write_item_sheet(writer, item_stats)

            # Sheet 4: 时段统计
            self._write_period_sheet(writer, period_stats)

            # Sheet 5: 星期统计
            self._write_weekday_sheet(writer, weekday_stats)

            # Sheet 6: 断点明细
            self._write_breakpoint_sheet(writer, breakpoints)

        return str(output_path)

    def _write_overall_sheet(
        self,
        writer: pd.ExcelWriter,
        overall_stats: Optional[OverallStatistics],
        title: str,
        generated_time: str,
    ):
        """写入整体概览Sheet"""
        rows = [
            [title],
            [""],
            ["生成时间", generated_time],
            [""],
            ["【整体指标】"],
            ["指标", "数值", "说明"],
            ["总危急值数", overall_stats.total_count if overall_stats else 0, ""],
            ["已确认数", overall_stats.confirmed_count if overall_stats else 0, ""],
            ["断链数", overall_stats.broken_count if overall_stats else 0, "只有发出无确认的链路"],
            ["确认率", f"{overall_stats.confirmation_rate * 100:.2f}%" if overall_stats and overall_stats.total_count > 0 else "0.00%", ""],
            ["平均响应时长(分钟)", f"{overall_stats.avg_response_time:.2f}" if overall_stats and overall_stats.avg_response_time else "N/A", ""],
            ["超时数", overall_stats.timeout_count if overall_stats else 0, "总响应时长超过30分钟"],
            ["超时率", f"{overall_stats.timeout_rate * 100:.2f}%" if overall_stats and overall_stats.total_count > 0 else "0.00%", ""],
            [""],
            ["【严重等级分布】"],
            ["等级", "数量", ""],
            ["正常", overall_stats.normal_count if overall_stats else 0, ""],
            ["警告", overall_stats.warning_count if overall_stats else 0, ""],
            ["严重", overall_stats.serious_count if overall_stats else 0, ""],
            ["危急", overall_stats.critical_count if overall_stats else 0, ""],
            [""],
            ["【状态分布】"],
            ["状态", "数量", ""],
            ["待通知", overall_stats.pending_count if overall_stats else 0, ""],
            ["已通知", overall_stats.notified_count if overall_stats else 0, ""],
            ["已确认", overall_stats.acknowledged_count if overall_stats else 0, ""],
            ["已处理", overall_stats.handled_count if overall_stats else 0, ""],
            [""],
            ["【平均各阶段时长(分钟)】"],
            ["阶段", "平均时长", ""],
            ["通知时长", f"{overall_stats.avg_time_to_notify:.2f}" if overall_stats and overall_stats.avg_time_to_notify else "N/A", ""],
            ["确认时长", f"{overall_stats.avg_time_to_acknowledge:.2f}" if overall_stats and overall_stats.avg_time_to_acknowledge else "N/A", ""],
            ["处理时长", f"{overall_stats.avg_time_to_handle:.2f}" if overall_stats and overall_stats.avg_time_to_handle else "N/A", ""],
            [""],
            ["【涉及范围】"],
            ["类型", "数量", ""],
            ["科室数", overall_stats.unique_depts if overall_stats else 0, ""],
            ["检验项目数", overall_stats.unique_test_items if overall_stats else 0, ""],
        ]

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="整体概览", index=False, header=False, startrow=0)

        # 调整列宽
        ws = writer.sheets["整体概览"]
        ws.column_dimensions["A"].width = 25
        ws.column_dimensions["B"].width = 20
        ws.column_dimensions["C"].width = 30

    def _write_dept_sheet(
        self,
        writer: pd.ExcelWriter,
        dept_stats: Optional[List[DeptStatistics]],
    ):
        """写入科室统计Sheet"""
        if not dept_stats:
            df = pd.DataFrame(columns=["科室", "科室编码", "总数", "已确认", "断链", "确认率", "平均时长", "超时数", "超时率"])
            df.to_excel(writer, sheet_name="科室统计", index=False)
            return

        rows = []
        for ds in dept_stats:
            rows.append({
                "科室": _safe_excel_value(ds.dept),
                "科室编码": _safe_excel_value(ds.dept_code),
                "总数": _safe_excel_value(ds.total_count, 0),
                "已确认": _safe_excel_value(ds.confirmed_count, 0),
                "断链": _safe_excel_value(ds.broken_count, 0),
                "确认率": _safe_excel_value(f"{ds.confirmation_rate * 100:.2f}%") if ds.confirmation_rate is not None else "N/A",
                "平均时长(分钟)": _safe_excel_value(f"{ds.avg_response_time:.2f}") if ds.avg_response_time is not None else "N/A",
                "超时数": _safe_excel_value(ds.timeout_count, 0),
                "超时率": _safe_excel_value(f"{ds.timeout_rate * 100:.2f}%") if ds.timeout_rate is not None else "N/A",
                "上午数": _safe_excel_value(ds.morning_count, 0),
                "下午数": _safe_excel_value(ds.afternoon_count, 0),
                "夜班数": _safe_excel_value(ds.night_count, 0),
                "假日数": _safe_excel_value(ds.holiday_count, 0),
                "正常数": _safe_excel_value(ds.normal_count, 0),
                "警告数": _safe_excel_value(ds.warning_count, 0),
                "严重数": _safe_excel_value(ds.serious_count, 0),
                "危急数": _safe_excel_value(ds.critical_count, 0),
            })

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="科室统计", index=False)

        ws = writer.sheets["科室统计"]
        widths = [15, 12, 8, 8, 8, 10, 15, 8, 10, 10, 10, 10, 10, 8, 8, 8, 8]
        for col_idx, width in enumerate(widths, start=1):
            try:
                col_letter = chr(64 + col_idx) if col_idx <= 26 else None
                if col_letter:
                    ws.column_dimensions[col_letter].width = width
            except (ValueError, TypeError):
                pass

    def _write_item_sheet(
        self,
        writer: pd.ExcelWriter,
        item_stats: Optional[List[TestItemStatistics]],
    ):
        """写入检验项目统计Sheet"""
        if not item_stats:
            df = pd.DataFrame(columns=["检验项目", "总数", "已确认", "断链", "确认率", "平均时长", "超时数", "超时率"])
            df.to_excel(writer, sheet_name="检验项目统计", index=False)
            return

        rows = []
        for ts in item_stats:
            rows.append({
                "检验项目": _safe_excel_value(ts.test_item),
                "总数": _safe_excel_value(ts.total_count, 0),
                "已确认": _safe_excel_value(ts.confirmed_count, 0),
                "断链": _safe_excel_value(ts.broken_count, 0),
                "确认率": _safe_excel_value(f"{ts.confirmation_rate * 100:.2f}%") if ts.confirmation_rate is not None else "N/A",
                "平均时长(分钟)": _safe_excel_value(f"{ts.avg_response_time:.2f}") if ts.avg_response_time is not None else "N/A",
                "超时数": _safe_excel_value(ts.timeout_count, 0),
                "超时率": _safe_excel_value(f"{ts.timeout_rate * 100:.2f}%") if ts.timeout_rate is not None else "N/A",
            })

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="检验项目统计", index=False)

        ws = writer.sheets["检验项目统计"]
        widths = [20, 8, 8, 8, 10, 15, 8, 10]
        for col_idx, width in enumerate(widths, start=1):
            try:
                col_letter = chr(64 + col_idx) if col_idx <= 26 else None
                if col_letter:
                    ws.column_dimensions[col_letter].width = width
            except (ValueError, TypeError):
                pass

    def _write_period_sheet(
        self,
        writer: pd.ExcelWriter,
        period_stats: Optional[List[TimePeriodStatistics]],
    ):
        """写入时段统计Sheet"""
        if not period_stats:
            df = pd.DataFrame(columns=["时段", "总数", "已确认", "断链", "确认率", "平均时长", "超时数", "超时率"])
            df.to_excel(writer, sheet_name="时段统计", index=False)
            return

        rows = []
        for ps in period_stats:
            rows.append({
                "时段": _safe_excel_value(ps.period_name),
                "总数": _safe_excel_value(ps.total_count, 0),
                "已确认": _safe_excel_value(ps.confirmed_count, 0),
                "断链": _safe_excel_value(ps.broken_count, 0),
                "确认率": _safe_excel_value(f"{ps.confirmation_rate * 100:.2f}%") if ps.confirmation_rate is not None else "N/A",
                "平均时长(分钟)": _safe_excel_value(f"{ps.avg_response_time:.2f}") if ps.avg_response_time is not None else "N/A",
                "超时数": _safe_excel_value(ps.timeout_count, 0),
                "超时率": _safe_excel_value(f"{ps.timeout_rate * 100:.2f}%") if ps.timeout_rate is not None else "N/A",
            })

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="时段统计", index=False)

        ws = writer.sheets["时段统计"]
        widths = [25, 8, 8, 8, 10, 15, 8, 10]
        for col_idx, width in enumerate(widths, start=1):
            try:
                col_letter = chr(64 + col_idx) if col_idx <= 26 else None
                if col_letter:
                    ws.column_dimensions[col_letter].width = width
            except (ValueError, TypeError):
                pass

    def _write_weekday_sheet(
        self,
        writer: pd.ExcelWriter,
        weekday_stats: Optional[List[WeekdayStatistics]],
    ):
        """写入星期统计Sheet"""
        if not weekday_stats:
            df = pd.DataFrame(columns=["星期", "总数", "已确认", "断链", "确认率", "平均时长", "超时数", "超时率"])
            df.to_excel(writer, sheet_name="星期统计", index=False)
            return

        rows = []
        for ws_item in weekday_stats:
            rows.append({
                "星期": _safe_excel_value(ws_item.weekday),
                "总数": _safe_excel_value(ws_item.total_count, 0),
                "已确认": _safe_excel_value(ws_item.confirmed_count, 0),
                "断链": _safe_excel_value(ws_item.broken_count, 0),
                "确认率": _safe_excel_value(f"{ws_item.confirmation_rate * 100:.2f}%") if ws_item.confirmation_rate is not None else "N/A",
                "平均时长(分钟)": _safe_excel_value(f"{ws_item.avg_response_time:.2f}") if ws_item.avg_response_time is not None else "N/A",
                "超时数": _safe_excel_value(ws_item.timeout_count, 0),
                "超时率": _safe_excel_value(f"{ws_item.timeout_rate * 100:.2f}%") if ws_item.timeout_rate is not None else "N/A",
            })

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="星期统计", index=False)

        ws = writer.sheets["星期统计"]
        widths = [12, 8, 8, 8, 10, 15, 8, 10]
        for col_idx, width in enumerate(widths, start=1):
            try:
                col_letter = chr(64 + col_idx) if col_idx <= 26 else None
                if col_letter:
                    ws.column_dimensions[col_letter].width = width
            except (ValueError, TypeError):
                pass

    def _write_breakpoint_sheet(
        self,
        writer: pd.ExcelWriter,
        breakpoints: Optional[List[Any]],
    ):
        """写入断点明细Sheet"""
        if not breakpoints:
            df = pd.DataFrame(columns=["科室", "检验项目", "断点描述", "严重等级", "超时阈值(分钟)", "实际时长(分钟)"])
            df.to_excel(writer, sheet_name="断点明细", index=False)
            return

        rows = []
        for bp in breakpoints:
            try:
                # 尝试从断点对象中提取属性
                dept = getattr(bp, "dept", getattr(bp, "department", ""))
                test_item = getattr(bp, "test_item", getattr(bp, "item", ""))
                description = getattr(bp, "description", str(bp))
                severity = getattr(bp, "severity", getattr(bp, "level", ""))
                if hasattr(severity, "value"):
                    severity = severity.value
                threshold = getattr(bp, "threshold", getattr(bp, "time_limit", ""))
                actual_time = getattr(bp, "actual_time", getattr(bp, "time", ""))

                rows.append({
                    "科室": _safe_excel_value(dept),
                    "检验项目": _safe_excel_value(test_item),
                    "断点描述": _safe_excel_value(description),
                    "严重等级": _safe_excel_value(severity),
                    "超时阈值(分钟)": _safe_excel_value(threshold),
                    "实际时长(分钟)": _safe_excel_value(actual_time),
                })
            except Exception:
                # 跳过无法解析的断点
                continue

        if not rows:
            df = pd.DataFrame(columns=["科室", "检验项目", "断点描述", "严重等级", "超时阈值(分钟)", "实际时长(分钟)"])
            df.to_excel(writer, sheet_name="断点明细", index=False)
            return

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="断点明细", index=False)

        ws = writer.sheets["断点明细"]
        widths = [15, 15, 40, 10, 15, 15]
        for col_idx, width in enumerate(widths, start=1):
            try:
                col_letter = chr(64 + col_idx) if col_idx <= 26 else None
                if col_letter:
                    ws.column_dimensions[col_letter].width = width
            except (ValueError, TypeError):
                pass
