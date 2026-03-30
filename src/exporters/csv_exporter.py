"""
CSV导出器
将危急值链路详情导出为CSV格式，供质控科存档
"""

from datetime import datetime
from pathlib import Path
from typing import List, Optional, Any

import pandas as pd

from ..models import ChainLink, ChainStatus, SeverityLevel


class CSVExportError(Exception):
    """CSV导出异常"""
    pass


def _safe_str(value: Any, default: str = "") -> str:
    """安全地转换值为字符串"""
    if value is None:
        return default
    try:
        return str(value)
    except (TypeError, ValueError):
        return default


def _safe_format_time(value: Any, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """安全地格式化时间"""
    if value is None:
        return ""
    try:
        if hasattr(value, 'strftime'):
            return value.strftime(fmt)
        return str(value)
    except (TypeError, ValueError, AttributeError):
        return ""


def _safe_format_float(value: Any, fmt: str = ".2f") -> str:
    """安全地格式化浮点数"""
    if value is None:
        return ""
    try:
        return format(float(value), fmt)
    except (TypeError, ValueError):
        return ""


class CSVExporter:
    """
    CSV导出器
    将链路数据导出为CSV文件
    """

    def export_chains(
        self,
        chains: List[ChainLink],
        output_path: str,
        include_break_chains: bool = True,
    ) -> str:
        """
        导出链路详情为CSV

        Args:
            chains: 链路列表
            output_path: 输出文件路径
            include_break_chains: 是否包含断链数据

        Returns:
            输出文件路径
        """
        # 定义列顺序
        columns = [
            "患者ID", "患者姓名", "科室", "科室编码", "检验项目", "危急值",
            "检验单号", "报告时间", "检验操作员", "确认人", "确认人角色",
            "确认时间", "确认方式", "采取行动", "链路状态", "严重等级",
            "通知时长(分钟)", "确认时长(分钟)", "处理时长(分钟)", "总时长(分钟)", "备注"
        ]

        # 空数据时创建仅有表头的CSV文件
        if not chains:
            df_empty = pd.DataFrame(columns=columns)
            df_empty.to_csv(output_path, index=False, encoding="utf-8-sig")
            return output_path

        # 过滤断链
        if not include_break_chains:
            chains = [c for c in chains if not c.is_broken()]

        if not chains:
            df_empty = pd.DataFrame(columns=columns)
            df_empty.to_csv(output_path, index=False, encoding="utf-8-sig")
            return output_path

        # 转换为DataFrame
        rows = []
        for chain in chains:
            try:
                row = {
                    "患者ID": _safe_str(chain.patient_id),
                    "患者姓名": _safe_str(chain.patient_name),
                    "科室": _safe_str(chain.dept),
                    "科室编码": _safe_str(chain.dept_code),
                    "检验项目": _safe_str(chain.test_item),
                    "危急值": _safe_str(chain.critical_value),
                    "检验单号": _safe_str(chain.order_no),
                    "报告时间": _safe_format_time(chain.report_time),
                    "检验操作员": _safe_str(chain.lab_operator),
                    "确认人": _safe_str(chain.confirmer),
                    "确认人角色": _safe_str(chain.confirmer_role),
                    "确认时间": _safe_format_time(chain.confirm_time),
                    "确认方式": _safe_str(chain.confirm_method),
                    "采取行动": _safe_str(chain.action_taken),
                    "链路状态": _safe_str(chain.status.value) if chain.status else "",
                    "严重等级": _safe_str(chain.severity.value) if chain.severity else "",
                    "通知时长(分钟)": _safe_format_float(chain.time_to_notify),
                    "确认时长(分钟)": _safe_format_float(chain.time_to_acknowledge),
                    "处理时长(分钟)": _safe_format_float(chain.time_to_handle),
                    "总时长(分钟)": _safe_format_float(chain.total_time),
                    "备注": _safe_str(chain.notes),
                }
                rows.append(row)
            except Exception as e:
                # 跳过无法序列化的行
                continue

        if not rows:
            raise CSVExportError("无法序列化任何链路数据")

        df = pd.DataFrame(rows, columns=columns)

        # 确保输出目录存在
        output_path = Path(output_path)
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
        except (OSError, PermissionError) as e:
            raise CSVExportError(f"无法创建输出目录: {e}")

        # 导出CSV
        try:
            df.to_csv(output_path, index=False, encoding="utf-8-sig")
        except (OSError, PermissionError, pd.errors) as e:
            raise CSVExportError(f"无法写入CSV文件: {e}")

        return str(output_path)

    def export_break_chains_only(
        self,
        chains: List[ChainLink],
        output_path: str,
    ) -> str:
        """
        仅导出断链数据

        Args:
            chains: 链路列表
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        break_chains = [c for c in chains if c.is_broken()]
        return self.export_chains(break_chains, output_path, include_break_chains=True)

    def export_summary_csv(
        self,
        chains: List[ChainLink],
        output_path: str,
    ) -> str:
        """
        导出汇总统计CSV

        Args:
            chains: 链路列表
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        if not chains:
            raise CSVExportError("链路数据为空，无法导出")

        # 计算汇总数据
        total = len(chains)
        broken = sum(1 for c in chains if c.is_broken())
        confirmed = total - broken

        response_times = []
        for c in chains:
            try:
                if c.total_time is not None and not c.is_broken():
                    response_times.append(c.total_time)
            except (TypeError, ValueError):
                pass

        try:
            avg_response = sum(response_times) / len(response_times) if response_times else None
        except (TypeError, ValueError):
            avg_response = None

        timeout_count = 0
        for c in chains:
            try:
                if not c.is_broken() and c.total_time is not None and c.total_time > 30.0:
                    timeout_count += 1
            except (TypeError, ValueError):
                pass

        confirmation_rate_str = "0.00%"
        timeout_rate_str = "0.00%"
        avg_response_str = "N/A"

        try:
            if total > 0:
                confirmation_rate_str = f"{confirmed / total * 100:.2f}%"
                timeout_rate_str = f"{timeout_count / total * 100:.2f}%"
        except (TypeError, ValueError, ZeroDivisionError):
            pass

        if avg_response is not None:
            try:
                avg_response_str = f"{avg_response:.2f}"
            except (TypeError, ValueError):
                pass

        rows = [
            {"指标": "总危急值数", "数值": total},
            {"指标": "已确认数", "数值": confirmed},
            {"指标": "断链数", "数值": broken},
            {"指标": "确认率", "数值": confirmation_rate_str},
            {"指标": "平均响应时长(分钟)", "数值": avg_response_str},
            {"指标": "超时数", "数值": timeout_count},
            {"指标": "超时率", "数值": timeout_rate_str},
        ]

        df = pd.DataFrame(rows)

        output_path = Path(output_path)
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(output_path, index=False, encoding="utf-8-sig")
        except (OSError, PermissionError, pd.errors) as e:
            raise CSVExportError(f"无法写入CSV文件: {e}")

        return str(output_path)
