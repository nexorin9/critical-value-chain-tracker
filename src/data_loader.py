"""
危急值数据读取模块
支持从 CSV/Excel/JSON 读取危急值日志和确认记录
支持目录批量读取和字段映射配置
"""

import json
import os
from pathlib import Path
from typing import Optional, Dict, List, Any, Union

import pandas as pd
from pandas.errors import EmptyDataError

from .models import (
    CriticalValueEvent,
    ConfirmationEvent,
    DataFieldMapping,
)


class DataLoaderError(Exception):
    """数据加载异常"""
    pass


class FieldMappingError(Exception):
    """字段映射异常"""
    pass


class DataLoadWarning:
    """数据加载警告信息（用于记录部分失败等非致命问题）"""
    def __init__(self):
        self.skipped_rows: List[int] = []
        self.parse_errors: List[Dict] = []
        self.empty_fields: List[Dict] = []

    def add_skipped_row(self, row_index: int, reason: str = ""):
        self.skipped_rows.append(row_index)

    def add_parse_error(self, row_index: int, field: str, error: str):
        self.parse_errors.append({"row": row_index, "field": field, "error": error})

    def add_empty_field(self, row_index: int, field: str):
        self.empty_fields.append({"row": row_index, "field": field})

    def summary(self) -> Dict:
        return {
            "skipped_count": len(self.skipped_rows),
            "parse_error_count": len(self.parse_errors),
            "empty_field_count": len(self.empty_fields),
        }

    def has_issues(self) -> bool:
        return bool(self.skipped_rows or self.parse_errors or self.empty_fields)


class CSVLoader:
    """CSV 文件加载器"""

    def __init__(self, field_mapping: Optional[DataFieldMapping] = None):
        self.field_mapping = field_mapping or DataFieldMapping()
        self.warning = DataLoadWarning()

    def load(
        self,
        file_path: Union[str, Path],
        event_type: str = "critical_value"
    ) -> List[Union[CriticalValueEvent, ConfirmationEvent]]:
        """
        加载 CSV 文件

        Args:
            file_path: 文件路径
            event_type: 事件类型，"critical_value" 或 "confirmation"

        Returns:
            事件列表
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise DataLoaderError(f"文件不存在: {file_path}")

        try:
            df = pd.read_csv(file_path, encoding="utf-8")
        except UnicodeDecodeError:
            try:
                df = pd.read_csv(file_path, encoding="gbk")
            except UnicodeDecodeError:
                df = pd.read_csv(file_path, encoding="gb18030")
        except EmptyDataError:
            raise DataLoaderError(f"文件为空: {file_path}")

        if df.empty:
            raise DataLoaderError(f"文件为空: {file_path}")

        if event_type == "critical_value":
            return self._parse_critical_values(df)
        elif event_type == "confirmation":
            return self._parse_confirmations(df)
        else:
            raise DataLoaderError(f"未知事件类型: {event_type}")

    def load_chunked(
        self,
        file_path: Union[str, Path],
        event_type: str = "critical_value",
        chunk_size: int = 10000
    ):
        """
        分块加载 CSV 文件（用于大文件性能优化）

        Args:
            file_path: 文件路径
            event_type: 事件类型
            chunk_size: 每块行数

        Yields:
            事件列表（每块一个列表）
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise DataLoaderError(f"文件不存在: {file_path}")

        # 确定编码
        encoding = "utf-8"
        try:
            pd.read_csv(file_path, encoding="utf-8", nrows=1)
        except UnicodeDecodeError:
            try:
                pd.read_csv(file_path, encoding="gbk", nrows=1)
                encoding = "gbk"
            except UnicodeDecodeError:
                encoding = "gb18030"

        # 分块读取
        for chunk_df in pd.read_csv(file_path, encoding=encoding, chunksize=chunk_size):
            if chunk_df.empty:
                continue

            if event_type == "critical_value":
                yield self._parse_critical_values(chunk_df)
            elif event_type == "confirmation":
                yield self._parse_confirmations(chunk_df)

    def _parse_critical_values(self, df: pd.DataFrame) -> List[CriticalValueEvent]:
        """解析危急值事件"""
        events = []
        fm = self.field_mapping
        self.warning = DataLoadWarning()  # 重置警告

        for idx, row in df.iterrows():
            try:
                # 检查关键字段是否存在
                missing_fields = []
                for field in [fm.cv_patient_id, fm.cv_patient_name, fm.cv_test_item,
                               fm.cv_critical_value, fm.cv_dept, fm.cv_dept_code, fm.cv_report_time]:
                    if field not in row or pd.isna(row[field]):
                        missing_fields.append(field)

                if missing_fields:
                    self.warning.add_empty_field(idx, ", ".join(missing_fields))
                    continue

                event = CriticalValueEvent(
                    patient_id=str(row[fm.cv_patient_id]),
                    patient_name=str(row[fm.cv_patient_name]),
                    test_item=str(row[fm.cv_test_item]),
                    critical_value=str(row[fm.cv_critical_value]),
                    unit=str(row.get(fm.cv_unit, "") or ""),
                    reference_range=str(row.get(fm.cv_reference_range, "") or ""),
                    dept=str(row[fm.cv_dept]),
                    dept_code=str(row[fm.cv_dept_code]),
                    specimen_type=str(row.get(fm.cv_specimen_type, "") or ""),
                    order_no=str(row.get(fm.cv_order_no, "") or ""),
                    report_time=pd.to_datetime(row[fm.cv_report_time]),
                    lab_code=str(row.get(fm.cv_lab_code, "") or ""),
                    lab_operator=str(row.get(fm.cv_lab_operator, "") or ""),
                )
                events.append(event)
            except KeyError as e:
                self.warning.add_parse_error(idx, str(e), "字段不存在")
                continue
            except ValueError as e:
                self.warning.add_parse_error(idx, "report_time", str(e))
                continue
            except Exception as e:
                self.warning.add_parse_error(idx, "unknown", str(e))
                continue

        return events

    def _parse_confirmations(self, df: pd.DataFrame) -> List[ConfirmationEvent]:
        """解析确认事件"""
        events = []
        fm = self.field_mapping
        self.warning = DataLoadWarning()  # 重置警告

        for idx, row in df.iterrows():
            try:
                # 检查关键字段是否存在
                missing_fields = []
                for field in [fm.ce_patient_id, fm.ce_test_item, fm.ce_critical_value,
                               fm.ce_report_time, fm.ce_confirmer, fm.ce_confirm_time,
                               fm.ce_dept, fm.ce_dept_code]:
                    if field not in row or pd.isna(row[field]):
                        missing_fields.append(field)

                if missing_fields:
                    self.warning.add_empty_field(idx, ", ".join(missing_fields))
                    continue

                event = ConfirmationEvent(
                    patient_id=str(row[fm.ce_patient_id]),
                    test_item=str(row[fm.ce_test_item]),
                    critical_value=str(row[fm.ce_critical_value]),
                    report_time=pd.to_datetime(row[fm.ce_report_time]),
                    confirmer=str(row[fm.ce_confirmer]),
                    confirmer_role=str(row.get(fm.ce_confirmer_role, "") or ""),
                    confirm_time=pd.to_datetime(row[fm.ce_confirm_time]),
                    confirm_method=str(row.get(fm.ce_confirm_method, "") or ""),
                    dept=str(row[fm.ce_dept]),
                    dept_code=str(row[fm.ce_dept_code]),
                    action_taken=str(row.get(fm.ce_action_taken, "") or ""),
                    notes=str(row.get(fm.ce_notes, "") or ""),
                )
                events.append(event)
            except KeyError as e:
                self.warning.add_parse_error(idx, str(e), "字段不存在")
                continue
            except ValueError as e:
                self.warning.add_parse_error(idx, "datetime", str(e))
                continue
            except Exception as e:
                self.warning.add_parse_error(idx, "unknown", str(e))
                continue

        return events


class ExcelLoader:
    """Excel 文件加载器"""

    def __init__(self, field_mapping: Optional[DataFieldMapping] = None):
        self.field_mapping = field_mapping or DataFieldMapping()
        self.csv_loader = CSVLoader(field_mapping)

    def load(
        self,
        file_path: Union[str, Path],
        event_type: str = "critical_value",
        sheet_name: Optional[str] = None
    ) -> List[Union[CriticalValueEvent, ConfirmationEvent]]:
        """
        加载 Excel 文件

        Args:
            file_path: 文件路径
            event_type: 事件类型
            sheet_name: 工作表名称，默认为第一个工作表

        Returns:
            事件列表
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise DataLoaderError(f"文件不存在: {file_path}")

        try:
            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl")
            else:
                df = pd.read_excel(file_path, engine="openpyxl")
        except Exception as e:
            raise DataLoaderError(f"读取 Excel 文件失败: {file_path}, 错误: {e}")

        if df.empty:
            raise DataLoaderError(f"Excel 文件为空: {file_path}")

        if event_type == "critical_value":
            return self.csv_loader._parse_critical_values(df)
        elif event_type == "confirmation":
            return self.csv_loader._parse_confirmations(df)
        else:
            raise DataLoaderError(f"未知事件类型: {event_type}")


class JSONLoader:
    """JSON 文件加载器"""

    def __init__(self, field_mapping: Optional[DataFieldMapping] = None):
        self.field_mapping = field_mapping or DataFieldMapping()
        self.warning = DataLoadWarning()

    def load(
        self,
        file_path: Union[str, Path],
        event_type: str = "critical_value"
    ) -> List[Union[CriticalValueEvent, ConfirmationEvent]]:
        """
        加载 JSON 文件

        Args:
            file_path: 文件路径
            event_type: 事件类型

        Returns:
            事件列表
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise DataLoaderError(f"文件不存在: {file_path}")

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise DataLoaderError(f"JSON 解析失败: {file_path}, 错误: {e}")

        # 支持 JSON 数组格式
        if isinstance(data, list):
            records = data
        elif isinstance(data, dict):
            # 支持 {"critical_values": [...]} 或 {"confirmations": [...]} 格式
            if event_type == "critical_value":
                records = data.get("critical_values", data.get("data", []))
            else:
                records = data.get("confirmations", data.get("data", []))
        else:
            raise DataLoaderError(f"不支持的 JSON 格式: {file_path}")

        if not records:
            raise DataLoaderError(f"JSON 文件数据为空: {file_path}")

        if event_type == "critical_value":
            return self._parse_critical_values(records)
        elif event_type == "confirmation":
            return self._parse_confirmations(records)
        else:
            raise DataLoaderError(f"未知事件类型: {event_type}")

    def _parse_critical_values(self, records: List[Dict]) -> List[CriticalValueEvent]:
        """解析危急值事件"""
        events = []
        fm = self.field_mapping
        self.warning = DataLoadWarning()

        for idx, record in enumerate(records):
            try:
                # 检查关键字段是否存在
                missing_fields = []
                for field in [fm.cv_patient_id, fm.cv_patient_name, fm.cv_test_item,
                               fm.cv_critical_value, fm.cv_dept, fm.cv_dept_code, fm.cv_report_time]:
                    val = record.get(field)
                    if val is None or (isinstance(val, str) and not val.strip()):
                        missing_fields.append(field)

                if missing_fields:
                    self.warning.add_empty_field(idx, ", ".join(missing_fields))
                    continue

                event = CriticalValueEvent(
                    patient_id=str(record.get(fm.cv_patient_id, "")),
                    patient_name=str(record.get(fm.cv_patient_name, "")),
                    test_item=str(record.get(fm.cv_test_item, "")),
                    critical_value=str(record.get(fm.cv_critical_value, "")),
                    unit=str(record.get(fm.cv_unit, "") or ""),
                    reference_range=str(record.get(fm.cv_reference_range, "") or ""),
                    dept=str(record.get(fm.cv_dept, "")),
                    dept_code=str(record.get(fm.cv_dept_code, "")),
                    specimen_type=str(record.get(fm.cv_specimen_type, "") or ""),
                    order_no=str(record.get(fm.cv_order_no, "") or ""),
                    report_time=pd.to_datetime(record.get(fm.cv_report_time)),
                    lab_code=str(record.get(fm.cv_lab_code, "") or ""),
                    lab_operator=str(record.get(fm.cv_lab_operator, "") or ""),
                )
                events.append(event)
            except KeyError as e:
                self.warning.add_parse_error(idx, str(e), "字段不存在")
                continue
            except ValueError as e:
                self.warning.add_parse_error(idx, "report_time", str(e))
                continue
            except Exception as e:
                self.warning.add_parse_error(idx, "unknown", str(e))
                continue

        return events

    def _parse_confirmations(self, records: List[Dict]) -> List[ConfirmationEvent]:
        """解析确认事件"""
        events = []
        fm = self.field_mapping
        self.warning = DataLoadWarning()

        for idx, record in enumerate(records):
            try:
                # 检查关键字段是否存在
                missing_fields = []
                for field in [fm.ce_patient_id, fm.ce_test_item, fm.ce_critical_value,
                               fm.ce_report_time, fm.ce_confirmer, fm.ce_confirm_time,
                               fm.ce_dept, fm.ce_dept_code]:
                    val = record.get(field)
                    if val is None or (isinstance(val, str) and not val.strip()):
                        missing_fields.append(field)

                if missing_fields:
                    self.warning.add_empty_field(idx, ", ".join(missing_fields))
                    continue

                event = ConfirmationEvent(
                    patient_id=str(record.get(fm.ce_patient_id, "")),
                    test_item=str(record.get(fm.ce_test_item, "")),
                    critical_value=str(record.get(fm.ce_critical_value, "")),
                    report_time=pd.to_datetime(record.get(fm.ce_report_time)),
                    confirmer=str(record.get(fm.ce_confirmer, "")),
                    confirmer_role=str(record.get(fm.ce_confirmer_role, "") or ""),
                    confirm_time=pd.to_datetime(record.get(fm.ce_confirm_time)),
                    confirm_method=str(record.get(fm.ce_confirm_method, "") or ""),
                    dept=str(record.get(fm.ce_dept, "")),
                    dept_code=str(record.get(fm.ce_dept_code, "")),
                    action_taken=str(record.get(fm.ce_action_taken, "") or ""),
                    notes=str(record.get(fm.ce_notes, "") or ""),
                )
                events.append(event)
            except KeyError as e:
                self.warning.add_parse_error(idx, str(e), "字段不存在")
                continue
            except ValueError as e:
                self.warning.add_parse_error(idx, "datetime", str(e))
                continue
            except Exception as e:
                self.warning.add_parse_error(idx, "unknown", str(e))
                continue

        return events


class DirectoryLoader:
    """目录批量加载器"""

    def __init__(self, field_mapping: Optional[DataFieldMapping] = None):
        self.field_mapping = field_mapping or DataFieldMapping()
        self.csv_loader = CSVLoader(field_mapping)
        self.excel_loader = ExcelLoader(field_mapping)
        self.json_loader = JSONLoader(field_mapping)

    def load_from_directory(
        self,
        dir_path: Union[str, Path],
        critical_value_pattern: str = "critical",
        confirmation_pattern: str = "confirm",
        recursive: bool = False
    ) -> tuple:
        """
        从目录批量加载数据文件

        Args:
            dir_path: 目录路径
            critical_value_pattern: 危急值文件名的匹配模式
            confirmation_pattern: 确认文件名的匹配模式
            recursive: 是否递归搜索子目录

        Returns:
            (危急值事件列表, 确认事件列表)
        """
        dir_path = Path(dir_path)

        if not dir_path.exists():
            raise DataLoaderError(f"目录不存在: {dir_path}")

        if not dir_path.is_dir():
            raise DataLoaderError(f"路径不是目录: {dir_path}")

        critical_values = []
        confirmations = []

        # 获取所有文件
        if recursive:
            files = list(dir_path.rglob("*"))
        else:
            files = list(dir_path.glob("*"))

        for file_path in files:
            if not file_path.is_file():
                continue

            suffix = file_path.suffix.lower()

            # 判断文件类型
            if critical_value_pattern.lower() in file_path.name.lower():
                event_type = "critical_value"
            elif confirmation_pattern.lower() in file_path.name.lower():
                event_type = "confirmation"
            else:
                # 无法根据文件名判断，跳过
                continue

            # 根据扩展名选择加载器
            try:
                if suffix == ".csv":
                    events = self.csv_loader.load(file_path, event_type)
                elif suffix in [".xlsx", ".xls"]:
                    events = self.excel_loader.load(file_path, event_type)
                elif suffix == ".json":
                    events = self.json_loader.load(file_path, event_type)
                else:
                    continue

                if event_type == "critical_value":
                    critical_values.extend(events)
                else:
                    confirmations.extend(events)

            except DataLoaderError:
                # 单个文件加载失败不影响其他文件
                continue

        return critical_values, confirmations


class DataLoader:
    """
    主数据加载器
    整合 CSV/Excel/JSON/目录批量加载
    """

    def __init__(self, field_mapping: Optional[DataFieldMapping] = None):
        self.field_mapping = field_mapping or DataFieldMapping()
        self.csv_loader = CSVLoader(self.field_mapping)
        self.excel_loader = ExcelLoader(self.field_mapping)
        self.json_loader = JSONLoader(self.field_mapping)
        self.directory_loader = DirectoryLoader(self.field_mapping)

    def load_critical_values(
        self,
        source: Union[str, Path]
    ) -> List[CriticalValueEvent]:
        """
        加载危急值事件

        Args:
            source: 文件路径或目录路径

        Returns:
            危急值事件列表
        """
        source_path = Path(source)

        if source_path.is_dir():
            cv_events, _ = self.directory_loader.load_from_directory(source_path)
            return cv_events
        else:
            suffix = source_path.suffix.lower()
            if suffix == ".csv":
                return self.csv_loader.load(source_path, "critical_value")
            elif suffix in [".xlsx", ".xls"]:
                return self.excel_loader.load(source_path, "critical_value")
            elif suffix == ".json":
                return self.json_loader.load(source_path, "critical_value")
            else:
                raise DataLoaderError(f"不支持的文件类型: {suffix}")

    def load_confirmations(
        self,
        source: Union[str, Path]
    ) -> List[ConfirmationEvent]:
        """
        加载确认事件

        Args:
            source: 文件路径或目录路径

        Returns:
            确认事件列表
        """
        source_path = Path(source)

        if source_path.is_dir():
            _, cf_events = self.directory_loader.load_from_directory(source_path)
            return cf_events
        else:
            suffix = source_path.suffix.lower()
            if suffix == ".csv":
                return self.csv_loader.load(source_path, "confirmation")
            elif suffix in [".xlsx", ".xls"]:
                return self.excel_loader.load(source_path, "confirmation")
            elif suffix == ".json":
                return self.json_loader.load(source_path, "confirmation")
            else:
                raise DataLoaderError(f"不支持的文件类型: {suffix}")

    def load_all(
        self,
        critical_value_source: Union[str, Path],
        confirmation_source: Union[str, Path]
    ) -> tuple:
        """
        加载所有数据

        Args:
            critical_value_source: 危急值数据源
            confirmation_source: 确认数据源

        Returns:
            (危急值事件列表, 确认事件列表)
        """
        cv_events = self.load_critical_values(critical_value_source)
        cf_events = self.load_confirmations(confirmation_source)
        return cv_events, cf_events

    def set_field_mapping(self, mapping: DataFieldMapping):
        """设置字段映射配置"""
        self.field_mapping = mapping
        self.csv_loader.field_mapping = mapping
        self.excel_loader.field_mapping = mapping
        self.json_loader.field_mapping = mapping
        self.directory_loader.field_mapping = mapping


def load_from_yaml_config(config_path: Union[str, Path]) -> DataFieldMapping:
    """
    从 YAML 配置文件加载字段映射

    Args:
        config_path: 配置文件路径

    Returns:
        字段映射配置对象
    """
    try:
        import yaml
    except ImportError:
        raise DataLoaderError("需要安装 pyyaml 库来读取 YAML 配置文件")

    config_path = Path(config_path)

    if not config_path.exists():
        raise DataLoaderError(f"配置文件不存在: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # 危急值字段映射
    cv_mapping = config.get("critical_value_mapping", {})
    # 确认事件字段映射
    ce_mapping = config.get("confirmation_mapping", {})

    mapping = DataFieldMapping(
        cv_patient_id=cv_mapping.get("patient_id", "patient_id"),
        cv_patient_name=cv_mapping.get("patient_name", "patient_name"),
        cv_test_item=cv_mapping.get("test_item", "test_item"),
        cv_critical_value=cv_mapping.get("critical_value", "critical_value"),
        cv_unit=cv_mapping.get("unit", "unit"),
        cv_reference_range=cv_mapping.get("reference_range", "reference_range"),
        cv_dept=cv_mapping.get("dept", "dept"),
        cv_dept_code=cv_mapping.get("dept_code", "dept_code"),
        cv_specimen_type=cv_mapping.get("specimen_type", "specimen_type"),
        cv_order_no=cv_mapping.get("order_no", "order_no"),
        cv_report_time=cv_mapping.get("report_time", "report_time"),
        cv_lab_code=cv_mapping.get("lab_code", "lab_code"),
        cv_lab_operator=cv_mapping.get("lab_operator", "lab_operator"),
        ce_patient_id=ce_mapping.get("patient_id", "patient_id"),
        ce_test_item=ce_mapping.get("test_item", "test_item"),
        ce_critical_value=ce_mapping.get("critical_value", "critical_value"),
        ce_report_time=ce_mapping.get("report_time", "report_time"),
        ce_confirmer=ce_mapping.get("confirmer", "confirmer"),
        ce_confirmer_role=ce_mapping.get("confirmer_role", "confirmer_role"),
        ce_confirm_time=ce_mapping.get("confirm_time", "confirm_time"),
        ce_confirm_method=ce_mapping.get("confirm_method", "confirm_method"),
        ce_dept=ce_mapping.get("dept", "dept"),
        ce_dept_code=ce_mapping.get("dept_code", "dept_code"),
        ce_action_taken=ce_mapping.get("action_taken", "action_taken"),
        ce_notes=ce_mapping.get("notes", "notes"),
    )

    return mapping


class ChunkedDataLoader:
    """
    分块数据加载器（用于大文件性能优化）
    使用 pandas chunk 读取避免一次性加载全量数据到内存
    """

    def __init__(self, field_mapping: Optional[DataFieldMapping] = None, chunk_size: int = 10000):
        """
        初始化分块数据加载器

        Args:
            field_mapping: 字段映射配置
            chunk_size: 每块行数，默认 10000
        """
        self.field_mapping = field_mapping or DataFieldMapping()
        self.chunk_size = chunk_size
        self.csv_loader = CSVLoader(self.field_mapping)

    def load_chunked_critical_values(
        self,
        file_path: Union[str, Path]
    ):
        """
        分块加载危急值数据

        Args:
            file_path: 文件路径

        Yields:
            分块的事件列表
        """
        yield from self.csv_loader.load_chunked(file_path, "critical_value", self.chunk_size)

    def load_chunked_confirmations(
        self,
        file_path: Union[str, Path]
    ):
        """
        分块加载确认数据

        Args:
            file_path: 文件路径

        Yields:
            分块的事件列表
        """
        yield from self.csv_loader.load_chunked(file_path, "confirmation", self.chunk_size)

    def load_all_chunked(
        self,
        critical_value_file: Union[str, Path],
        confirmation_file: Union[str, Path]
    ):
        """
        分块加载所有数据

        Args:
            critical_value_file: 危急值文件路径
            confirmation_file: 确认文件路径

        Yields:
            (危急值事件分块, 确认事件分块) 元组
        """
        cv_chunks = list(self.load_chunked_critical_values(critical_value_file))
        cf_chunks = list(self.load_chunked_confirmations(confirmation_file))
        return cv_chunks, cf_chunks


def estimate_file_size_category(file_path: Union[str, Path]) -> str:
    """
    根据文件大小估算数据量级别

    Args:
        file_path: 文件路径

    Returns:
        数据量级别: "small" (< 1万行), "medium" (1-10万行), "large" (10-50万行), "huge" (> 50万行)
    """
    file_path = Path(file_path)
    if not file_path.exists():
        return "unknown"

    size_bytes = file_path.stat().st_size
    # 估算：每行约 200 字节
    estimated_rows = size_bytes / 200

    if estimated_rows < 10000:
        return "small"
    elif estimated_rows < 100000:
        return "medium"
    elif estimated_rows < 500000:
        return "large"
    else:
        return "huge"


def get_recommended_chunk_size(file_path: Union[str, Path]) -> int:
    """
    根据文件大小获取推荐的分块大小

    Args:
        file_path: 文件路径

    Returns:
        推荐的 chunk_size
    """
    category = estimate_file_size_category(file_path)

    chunk_sizes = {
        "small": 10000,
        "medium": 20000,
        "large": 50000,
        "huge": 100000,
    }
    return chunk_sizes.get(category, 10000)
