"""
数据校验模块
对危急值数据和确认记录进行校验，生成校验报告
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Optional, Any, Tuple
from enum import Enum

import pandas as pd


class ValidationErrorType(Enum):
    """校验错误类型"""
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_PATIENT_ID = "INVALID_PATIENT_ID"
    INVALID_TIMESTAMP = "INVALID_TIMESTAMP"
    DATA_TYPE_MISMATCH = "DATA_TYPE_MISMATCH"
    EMPTY_VALUE = "EMPTY_VALUE"
    INVALID_FORMAT = "INVALID_FORMAT"
    INTEGRITY_FAILURE = "INTEGRITY_FAILURE"


@dataclass
class ValidationIssue:
    """校验问题"""
    row_index: int
    field_name: str
    error_type: ValidationErrorType
    error_message: str
    severity: str = "error"  # error, warning


@dataclass
class ValidationReport:
    """校验报告"""
    total_rows: int = 0
    valid_rows: int = 0
    invalid_rows: int = 0
    issues: List[ValidationIssue] = field(default_factory=list)
    warnings: List[ValidationIssue] = field(default_factory=list)
    is_valid: bool = True

    def add_issue(self, issue: ValidationIssue):
        """添加问题"""
        self.issues.append(issue)
        if issue.severity == "warning":
            self.warnings.append(issue)
        self.is_valid = False

    def summary(self) -> Dict[str, Any]:
        """生成汇总信息"""
        return {
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "invalid_rows": self.invalid_rows,
            "total_issues": len(self.issues),
            "warning_count": len(self.warnings),
            "error_count": len(self.issues) - len(self.warnings),
            "is_valid": self.is_valid,
        }

    def get_issues_by_field(self, field_name: str) -> List[ValidationIssue]:
        """按字段获取问题"""
        return [i for i in self.issues if i.field_name == field_name]

    def get_issues_by_type(self, error_type: ValidationErrorType) -> List[ValidationIssue]:
        """按类型获取问题"""
        return [i for i in self.issues if i.error_type == error_type]


class BaseValidator:
    """校验器基类"""

    def __init__(self):
        self.report = ValidationReport()

    def reset(self):
        """重置校验报告"""
        self.report = ValidationReport()

    def validate(self, df: pd.DataFrame) -> ValidationReport:
        """执行校验"""
        raise NotImplementedError


class CriticalValueValidator(BaseValidator):
    """
    危急值数据校验器
    检验输入 CSV/Excel 格式是否正确，必填字段是否存在
    """

    # 必填字段
    REQUIRED_FIELDS = [
        "patient_id",
        "patient_name",
        "test_item",
        "critical_value",
        "dept",
        "dept_code",
        "report_time",
    ]

    # 可选字段
    OPTIONAL_FIELDS = [
        "unit",
        "reference_range",
        "specimen_type",
        "order_no",
        "lab_code",
        "lab_operator",
    ]

    # 患者ID格式（支持多种格式）
    PATIENT_ID_PATTERNS = [
        r"^[A-Z0-9]{6,20}$",           # 标准格式：大写字母+数字，6-20位
        r"^[0-9]{8,18}$",              # 纯数字：8-18位（身份证类）
        r"^CV[0-9]{10}$",              # 特殊前缀格式
    ]

    def validate(self, df: pd.DataFrame) -> ValidationReport:
        """
        执行危急值数据校验

        Args:
            df: 危急值数据 DataFrame

        Returns:
            校验报告
        """
        self.reset()
        self.report.total_rows = len(df)

        if df.empty:
            self.report.is_valid = False
            return self.report

        # 1. 检查必填字段
        self._validate_required_fields(df)

        # 2. 检查患者ID格式
        self._validate_patient_id(df)

        # 3. 检查时间戳格式
        self._validate_timestamps(df)

        # 4. 检查数据完整性
        self._validate_data_integrity(df)

        # 计算有效行数
        invalid_rows = set()
        for issue in self.report.issues:
            if issue.severity == "error":
                invalid_rows.add(issue.row_index)

        self.report.invalid_rows = len(invalid_rows)
        self.report.valid_rows = self.report.total_rows - self.report.invalid_rows

        return self.report

    def _validate_required_fields(self, df: pd.DataFrame):
        """检查必填字段是否存在"""
        for field_name in self.REQUIRED_FIELDS:
            if field_name not in df.columns:
                # 字段完全不存在，整行标记为错误
                for idx in range(len(df)):
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name=field_name,
                        error_type=ValidationErrorType.MISSING_REQUIRED_FIELD,
                        error_message=f"缺少必填字段: {field_name}",
                        severity="error"
                    )
                    self.report.add_issue(issue)

    def _validate_patient_id(self, df: pd.DataFrame):
        """检查患者ID格式"""
        if "patient_id" not in df.columns:
            return

        for idx, row in df.iterrows():
            patient_id = str(row.get("patient_id", ""))

            if not patient_id or patient_id == "nan":
                issue = ValidationIssue(
                    row_index=idx,
                    field_name="patient_id",
                    error_type=ValidationErrorType.EMPTY_VALUE,
                    error_message="患者ID为空",
                    severity="error"
                )
                self.report.add_issue(issue)
                continue

            # 检查格式
            is_valid_format = False
            for pattern in self.PATIENT_ID_PATTERNS:
                if re.match(pattern, patient_id):
                    is_valid_format = True
                    break

            if not is_valid_format:
                # 不是错误，只给警告（有些系统可能用其他格式）
                issue = ValidationIssue(
                    row_index=idx,
                    field_name="patient_id",
                    error_type=ValidationErrorType.INVALID_PATIENT_ID,
                    error_message=f"患者ID格式可能异常: {patient_id}",
                    severity="warning"
                )
                self.report.add_issue(issue)

    def _validate_timestamps(self, df: pd.DataFrame):
        """检查时间戳格式"""
        if "report_time" not in df.columns:
            return

        timestamp_patterns = [
            r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$",  # 标准格式
            r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$",
            r"^\d{4}-\d{2}-\d{2}$",                    # 简单日期
            r"^\d{4}/\d{2}/\d{2}$",
        ]

        for idx, row in df.iterrows():
            report_time = row.get("report_time")

            if pd.isna(report_time) or str(report_time) == "nan":
                issue = ValidationIssue(
                    row_index=idx,
                    field_name="report_time",
                    error_type=ValidationErrorType.EMPTY_VALUE,
                    error_message="报告时间为空",
                    severity="error"
                )
                self.report.add_issue(issue)
                continue

            # 尝试解析时间
            try:
                if isinstance(report_time, str):
                    # 检查格式
                    is_valid_format = False
                    for pattern in timestamp_patterns:
                        if re.match(pattern, report_time):
                            is_valid_format = True
                            break

                    if not is_valid_format:
                        issue = ValidationIssue(
                            row_index=idx,
                            field_name="report_time",
                            error_type=ValidationErrorType.INVALID_TIMESTAMP,
                            error_message=f"时间格式异常: {report_time}",
                            severity="warning"
                        )
                        self.report.add_issue(issue)

                # 尝试转换为datetime
                pd.to_datetime(report_time)
            except Exception:
                issue = ValidationIssue(
                    row_index=idx,
                    field_name="report_time",
                    error_type=ValidationErrorType.INVALID_TIMESTAMP,
                    error_message=f"无法解析时间: {report_time}",
                    severity="error"
                )
                self.report.add_issue(issue)

    def _validate_data_integrity(self, df: pd.DataFrame):
        """检查数据完整性"""
        # 检查科室编码一致性
        if "dept" in df.columns and "dept_code" in df.columns:
            for idx, row in df.iterrows():
                dept = str(row.get("dept", "")).strip()
                dept_code = str(row.get("dept_code", "")).strip()

                if (not dept or dept == "nan") and (not dept_code or dept_code == "nan"):
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name="dept",
                        error_type=ValidationErrorType.INTEGRITY_FAILURE,
                        error_message="科室和科室编码均为空",
                        severity="warning"
                    )
                    self.report.add_issue(issue)

        # 检查检验项目和危急值
        if "test_item" in df.columns and "critical_value" in df.columns:
            for idx, row in df.iterrows():
                test_item = str(row.get("test_item", "")).strip()
                critical_value = str(row.get("critical_value", "")).strip()

                if not test_item or test_item == "nan":
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name="test_item",
                        error_type=ValidationErrorType.EMPTY_VALUE,
                        error_message="检验项目为空",
                        severity="warning"
                    )
                    self.report.add_issue(issue)

                if not critical_value or critical_value == "nan":
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name="critical_value",
                        error_type=ValidationErrorType.EMPTY_VALUE,
                        error_message="危急值为空",
                        severity="warning"
                    )
                    self.report.add_issue(issue)


class ConfirmationValidator(BaseValidator):
    """
    确认事件数据校验器
    """

    # 必填字段
    REQUIRED_FIELDS = [
        "patient_id",
        "test_item",
        "critical_value",
        "report_time",
        "confirmer",
        "confirm_time",
        "dept",
        "dept_code",
    ]

    # 可选字段
    OPTIONAL_FIELDS = [
        "confirmer_role",
        "confirm_method",
        "action_taken",
        "notes",
    ]

    def validate(self, df: pd.DataFrame) -> ValidationReport:
        """
        执行确认事件数据校验

        Args:
            df: 确认事件数据 DataFrame

        Returns:
            校验报告
        """
        self.reset()
        self.report.total_rows = len(df)

        if df.empty:
            self.report.is_valid = False
            return self.report

        # 1. 检查必填字段
        self._validate_required_fields(df)

        # 2. 检查患者ID格式
        self._validate_patient_id(df)

        # 3. 检查时间戳格式
        self._validate_timestamps(df)

        # 4. 检查数据完整性
        self._validate_data_integrity(df)

        # 计算有效行数
        invalid_rows = set()
        for issue in self.report.issues:
            if issue.severity == "error":
                invalid_rows.add(issue.row_index)

        self.report.invalid_rows = len(invalid_rows)
        self.report.valid_rows = self.report.total_rows - self.report.invalid_rows

        return self.report

    def _validate_required_fields(self, df: pd.DataFrame):
        """检查必填字段是否存在"""
        for field_name in self.REQUIRED_FIELDS:
            if field_name not in df.columns:
                for idx in range(len(df)):
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name=field_name,
                        error_type=ValidationErrorType.MISSING_REQUIRED_FIELD,
                        error_message=f"缺少必填字段: {field_name}",
                        severity="error"
                    )
                    self.report.add_issue(issue)

    def _validate_patient_id(self, df: pd.DataFrame):
        """检查患者ID格式"""
        if "patient_id" not in df.columns:
            return

        for idx, row in df.iterrows():
            patient_id = str(row.get("patient_id", ""))

            if not patient_id or patient_id == "nan":
                issue = ValidationIssue(
                    row_index=idx,
                    field_name="patient_id",
                    error_type=ValidationErrorType.EMPTY_VALUE,
                    error_message="患者ID为空",
                    severity="error"
                )
                self.report.add_issue(issue)

    def _validate_timestamps(self, df: pd.DataFrame):
        """检查时间戳格式"""
        timestamp_fields = ["report_time", "confirm_time"]

        for field_name in timestamp_fields:
            if field_name not in df.columns:
                continue

            for idx, row in df.iterrows():
                timestamp = row.get(field_name)

                if pd.isna(timestamp) or str(timestamp) == "nan":
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name=field_name,
                        error_type=ValidationErrorType.EMPTY_VALUE,
                        error_message=f"{field_name}为空",
                        severity="error"
                    )
                    self.report.add_issue(issue)
                    continue

                try:
                    pd.to_datetime(timestamp)
                except Exception:
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name=field_name,
                        error_type=ValidationErrorType.INVALID_TIMESTAMP,
                        error_message=f"无法解析时间: {timestamp}",
                        severity="error"
                    )
                    self.report.add_issue(issue)

        # 检查 confirm_time >= report_time
        if "report_time" in df.columns and "confirm_time" in df.columns:
            for idx, row in df.iterrows():
                try:
                    report_time = pd.to_datetime(row.get("report_time"))
                    confirm_time = pd.to_datetime(row.get("confirm_time"))
                    if confirm_time < report_time:
                        issue = ValidationIssue(
                            row_index=idx,
                            field_name="confirm_time",
                            error_type=ValidationErrorType.INTEGRITY_FAILURE,
                            error_message=f"确认时间早于报告时间: 报告{report_time}, 确认{confirm_time}",
                            severity="error"
                        )
                        self.report.add_issue(issue)
                except Exception:
                    # 时间解析失败，不再重复报错
                    pass

    def _validate_data_integrity(self, df: pd.DataFrame):
        """检查数据完整性"""
        # 检查确认人和确认时间的一致性
        if "confirmer" in df.columns and "confirm_time" in df.columns:
            for idx, row in df.iterrows():
                confirmer = str(row.get("confirmer", "")).strip()
                confirm_time = row.get("confirm_time")

                if confirmer and confirmer != "nan" and (pd.isna(confirm_time) or str(confirm_time) == "nan"):
                    issue = ValidationIssue(
                        row_index=idx,
                        field_name="confirm_time",
                        error_type=ValidationErrorType.INTEGRITY_FAILURE,
                        error_message="有确认人但确认时间为空",
                        severity="warning"
                    )
                    self.report.add_issue(issue)


class DataIntegrityValidator:
    """
    数据完整性校验器
    检查危急值和确认记录的关联完整性
    """

    def validate_linkage(
        self,
        cv_df: pd.DataFrame,
        cf_df: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        校验危急值和确认记录的关联完整性

        Args:
            cv_df: 危急值数据
            cf_df: 确认记录数据

        Returns:
            关联完整性报告
        """
        report = {
            "cv_total": len(cv_df),
            "cf_total": len(cf_df),
            "cv_unique_keys": 0,
            "cf_unique_keys": 0,
            "matched_keys": 0,
            "unmatched_cv_keys": [],
            "unmatched_cf_keys": [],
            "warnings": [],
        }

        if cv_df.empty or cf_df.empty:
            return report

        # 提取关联键
        cv_keys = set()
        for _, row in cv_df.iterrows():
            key = self._make_key(
                row.get("patient_id", ""),
                row.get("test_item", ""),
                row.get("report_time", "")
            )
            if key:
                cv_keys.add(key)

        cf_keys = set()
        for _, row in cf_df.iterrows():
            key = self._make_key(
                row.get("patient_id", ""),
                row.get("test_item", ""),
                row.get("report_time", "")
            )
            if key:
                cf_keys.add(key)

        report["cv_unique_keys"] = len(cv_keys)
        report["cf_unique_keys"] = len(cf_keys)

        # 匹配
        matched = cv_keys & cf_keys
        report["matched_keys"] = len(matched)

        # 未匹配
        unmatched_cv = cv_keys - cf_keys
        unmatched_cf = cf_keys - cv_keys

        # 限制返回数量
        report["unmatched_cv_keys"] = list(unmatched_cv)[:100]
        report["unmatched_cf_keys"] = list(unmatched_cf)[:100]

        # 生成警告
        if unmatched_cv:
            report["warnings"].append(
                f"有 {len(unmatched_cv)} 个危急值记录没有对应的确认记录（断链）"
            )

        if unmatched_cf:
            report["warnings"].append(
                f"有 {len(unmatched_cf)} 个确认记录没有对应的危急值记录（来源不明）"
            )

        return report

    def _make_key(self, patient_id: Any, test_item: Any, report_time: Any) -> Optional[str]:
        """生成关联键"""
        if pd.isna(patient_id) or pd.isna(report_time):
            return None
        try:
            report_time_str = pd.to_datetime(report_time).strftime("%Y%m%d%H%M%S")
            return f"{patient_id}_{test_item}_{report_time_str}"
        except Exception:
            return None


def validate_file(
    file_path: str,
    file_type: str = "critical_value"
) -> ValidationReport:
    """
    便捷函数：校验数据文件

    Args:
        file_path: 文件路径
        file_type: 文件类型，"critical_value" 或 "confirmation"

    Returns:
        校验报告
    """
    import os
    from pathlib import Path

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    suffix = file_path.suffix.lower()

    # 读取文件
    if suffix == ".csv":
        try:
            df = pd.read_csv(file_path, encoding="utf-8")
        except UnicodeDecodeError:
            try:
                df = pd.read_csv(file_path, encoding="gbk")
            except UnicodeDecodeError:
                df = pd.read_csv(file_path, encoding="gb18030")
    elif suffix in [".xlsx", ".xls"]:
        df = pd.read_excel(file_path, engine="openpyxl")
    elif suffix == ".json":
        import json
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            df = pd.DataFrame(data)
        else:
            df = pd.DataFrame([data])
    else:
        raise ValueError(f"不支持的文件类型: {suffix}")

    # 校验
    if file_type == "critical_value":
        validator = CriticalValueValidator()
    else:
        validator = ConfirmationValidator()

    return validator.validate(df)
