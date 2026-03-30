"""
数据校验模块单元测试
"""

import pytest
import pandas as pd
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.validators import (
    CriticalValueValidator,
    ConfirmationValidator,
    DataIntegrityValidator,
    ValidationIssue,
    ValidationErrorType,
    validate_file,
)


class TestCriticalValueValidator:
    """危急值数据校验器测试"""

    def test_validate_empty_dataframe(self):
        """测试空数据框"""
        validator = CriticalValueValidator()
        df = pd.DataFrame()
        report = validator.validate(df)

        assert report.total_rows == 0
        assert report.is_valid == False

    def test_validate_missing_required_fields(self):
        """测试缺少必填字段"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "patient_name": ["张三"],
            # 缺少 test_item, critical_value, dept, dept_code, report_time
        })
        report = validator.validate(df)

        assert report.is_valid == False
        # 应该有针对每个缺失字段的错误
        assert len(report.issues) > 0

    def test_validate_valid_data(self):
        """测试有效数据"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "patient_name": ["张三", "李四"],
            "test_item": ["K", "Na"],
            "critical_value": ["2.5", "130"],
            "dept": ["心内科", "急诊科"],
            "dept_code": ["D001", "D002"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
            "unit": ["mmol/L", "mmol/L"],
            "reference_range": ["3.5-5.5", "135-145"],
        })
        report = validator.validate(df)

        assert report.total_rows == 2
        # 有效数据不应有error级别问题
        error_issues = [i for i in report.issues if i.severity == "error"]
        assert len(error_issues) == 0

    def test_validate_invalid_patient_id(self):
        """测试无效患者ID格式"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["INVALID", "P002"],  # 无效格式
            "patient_name": ["张三", "李四"],
            "test_item": ["K", "Na"],
            "critical_value": ["2.5", "130"],
            "dept": ["心内科", "急诊科"],
            "dept_code": ["D001", "D002"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
        })
        report = validator.validate(df)

        # 无效格式应产生警告
        warning_issues = [i for i in report.issues if i.severity == "warning"]
        patient_id_warnings = [i for i in warning_issues if i.field_name == "patient_id"]
        assert len(patient_id_warnings) >= 1

    def test_validate_empty_patient_id(self):
        """测试空患者ID"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["", "P002"],
            "patient_name": ["张三", "李四"],
            "test_item": ["K", "Na"],
            "critical_value": ["2.5", "130"],
            "dept": ["心内科", "急诊科"],
            "dept_code": ["D001", "D002"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
        })
        report = validator.validate(df)

        error_issues = [i for i in report.issues if i.severity == "error"]
        empty_patient_id_errors = [i for i in error_issues if i.field_name == "patient_id"]
        assert len(empty_patient_id_errors) >= 1

    def test_validate_invalid_timestamp(self):
        """测试无效时间戳"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "patient_name": ["张三"],
            "test_item": ["K"],
            "critical_value": ["2.5"],
            "dept": ["心内科"],
            "dept_code": ["D001"],
            "report_time": ["invalid-time"],  # 无效时间格式
        })
        report = validator.validate(df)

        error_issues = [i for i in report.issues if i.severity == "error"]
        timestamp_errors = [i for i in error_issues if i.field_name == "report_time"]
        assert len(timestamp_errors) >= 1

    def test_validate_empty_timestamp(self):
        """测试空时间戳"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "patient_name": ["张三"],
            "test_item": ["K"],
            "critical_value": ["2.5"],
            "dept": ["心内科"],
            "dept_code": ["D001"],
            "report_time": [None],
        })
        report = validator.validate(df)

        error_issues = [i for i in report.issues if i.severity == "error"]
        timestamp_errors = [i for i in error_issues if i.field_name == "report_time"]
        assert len(timestamp_errors) >= 1

    def test_summary(self):
        """测试汇总信息"""
        validator = CriticalValueValidator()
        df = pd.DataFrame({
            "patient_id": ["P001", "P002", "P003"],
            "patient_name": ["张三", "李四", "王五"],
            "test_item": ["K", "Na", "Cl"],
            "critical_value": ["2.5", "130", "100"],
            "dept": ["心内科", "急诊科", "ICU"],
            "dept_code": ["D001", "D002", "D003"],
            "report_time": [
                "2024-01-01 10:00:00",
                "2024-01-01 11:00:00",
                "2024-01-01 12:00:00",
            ],
        })
        report = validator.validate(df)
        summary = report.summary()

        assert summary["total_rows"] == 3
        assert "valid_rows" in summary
        assert "invalid_rows" in summary
        assert "is_valid" in summary


class TestConfirmationValidator:
    """确认事件数据校验器测试"""

    def test_validate_empty_dataframe(self):
        """测试空数据框"""
        validator = ConfirmationValidator()
        df = pd.DataFrame()
        report = validator.validate(df)

        assert report.total_rows == 0
        assert report.is_valid == False

    def test_validate_valid_confirmation(self):
        """测试有效确认记录"""
        validator = ConfirmationValidator()
        df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "test_item": ["K", "Na"],
            "critical_value": ["2.5", "130"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
            "confirmer": ["医生A", "护士B"],
            "confirm_time": ["2024-01-01 10:05:00", "2024-01-01 11:10:00"],
            "dept": ["心内科", "急诊科"],
            "dept_code": ["D001", "D002"],
            "confirmer_role": ["医生", "护士"],
            "confirm_method": ["电话", "当面"],
        })
        report = validator.validate(df)

        assert report.total_rows == 2
        error_issues = [i for i in report.issues if i.severity == "error"]
        assert len(error_issues) == 0

    def test_validate_confirm_time_before_report_time(self):
        """测试确认时间早于报告时间"""
        validator = ConfirmationValidator()
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "test_item": ["K"],
            "critical_value": ["2.5"],
            "report_time": ["2024-01-01 11:00:00"],
            "confirmer": ["医生A"],
            "confirm_time": ["2024-01-01 10:00:00"],  # 早于报告时间
            "dept": ["心内科"],
            "dept_code": ["D001"],
        })
        report = validator.validate(df)

        error_issues = [i for i in report.issues if i.severity == "error"]
        time_errors = [i for i in error_issues if i.error_type.name == "INTEGRITY_FAILURE"]
        assert len(time_errors) >= 1

    def test_validate_missing_confirm_time(self):
        """测试缺少确认时间"""
        validator = ConfirmationValidator()
        df = pd.DataFrame({
            "patient_id": ["P001"],
            "test_item": ["K"],
            "critical_value": ["2.5"],
            "report_time": ["2024-01-01 10:00:00"],
            "confirmer": ["医生A"],
            "confirm_time": [None],  # 缺失
            "dept": ["心内科"],
            "dept_code": ["D001"],
        })
        report = validator.validate(df)

        error_issues = [i for i in report.issues if i.severity == "error"]
        assert len(error_issues) > 0


class TestDataIntegrityValidator:
    """数据完整性校验器测试"""

    def test_validate_empty_data(self):
        """测试空数据"""
        validator = DataIntegrityValidator()
        report = validator.validate_linkage(pd.DataFrame(), pd.DataFrame())

        assert report["cv_total"] == 0
        assert report["cf_total"] == 0

    def test_validate_perfect_linkage(self):
        """测试完美关联"""
        validator = DataIntegrityValidator()
        cv_df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "test_item": ["K", "Na"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
        })
        cf_df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "test_item": ["K", "Na"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
        })
        report = validator.validate_linkage(cv_df, cf_df)

        assert report["cv_total"] == 2
        assert report["cf_total"] == 2
        assert report["matched_keys"] == 2
        assert len(report["warnings"]) == 0

    def test_validate_broken_link(self):
        """测试断链"""
        validator = DataIntegrityValidator()
        cv_df = pd.DataFrame({
            "patient_id": ["P001", "P002"],
            "test_item": ["K", "Na"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
        })
        cf_df = pd.DataFrame({
            "patient_id": ["P001"],  # 缺少 P002 的确认
            "test_item": ["K"],
            "report_time": ["2024-01-01 10:00:00"],
        })
        report = validator.validate_linkage(cv_df, cf_df)

        assert report["matched_keys"] == 1
        assert len(report["unmatched_cv_keys"]) == 1
        assert len(report["warnings"]) >= 1

    def test_validate_orphan_confirmations(self):
        """测试孤立确认记录"""
        validator = DataIntegrityValidator()
        cv_df = pd.DataFrame({
            "patient_id": ["P001"],
            "test_item": ["K"],
            "report_time": ["2024-01-01 10:00:00"],
        })
        cf_df = pd.DataFrame({
            "patient_id": ["P001", "P002"],  # P002 无对应危急值
            "test_item": ["K", "Na"],
            "report_time": ["2024-01-01 10:00:00", "2024-01-01 11:00:00"],
        })
        report = validator.validate_linkage(cv_df, cf_df)

        assert len(report["unmatched_cf_keys"]) >= 1


class TestValidationIssue:
    """校验问题测试"""

    def test_issue_creation(self):
        """测试问题创建"""
        issue = ValidationIssue(
            row_index=0,
            field_name="patient_id",
            error_type=ValidationErrorType.EMPTY_VALUE,
            error_message="患者ID为空",
            severity="error"
        )

        assert issue.row_index == 0
        assert issue.field_name == "patient_id"
        assert issue.error_type == ValidationErrorType.EMPTY_VALUE
        assert issue.severity == "error"


class TestValidationReport:
    """校验报告测试"""

    def test_add_issue(self):
        """测试添加问题"""
        from src.validators import ValidationReport

        report = ValidationReport()
        issue = ValidationIssue(
            row_index=0,
            field_name="patient_id",
            error_type=ValidationErrorType.EMPTY_VALUE,
            error_message="患者ID为空",
            severity="error"
        )

        report.add_issue(issue)

        assert len(report.issues) == 1
        assert report.is_valid == False

    def test_get_issues_by_field(self):
        """测试按字段获取问题"""
        from src.validators import ValidationReport

        report = ValidationReport()
        report.add_issue(ValidationIssue(
            row_index=0,
            field_name="patient_id",
            error_type=ValidationErrorType.EMPTY_VALUE,
            error_message="患者ID为空",
            severity="error"
        ))
        report.add_issue(ValidationIssue(
            row_index=1,
            field_name="report_time",
            error_type=ValidationErrorType.EMPTY_VALUE,
            error_message="报告时间为空",
            severity="error"
        ))
        report.add_issue(ValidationIssue(
            row_index=2,
            field_name="patient_id",
            error_type=ValidationErrorType.INVALID_PATIENT_ID,
            error_message="患者ID格式异常",
            severity="warning"
        ))

        patient_id_issues = report.get_issues_by_field("patient_id")
        assert len(patient_id_issues) == 2

    def test_get_issues_by_type(self):
        """测试按类型获取问题"""
        from src.validators import ValidationReport

        report = ValidationReport()
        report.add_issue(ValidationIssue(
            row_index=0,
            field_name="patient_id",
            error_type=ValidationErrorType.EMPTY_VALUE,
            error_message="患者ID为空",
            severity="error"
        ))
        report.add_issue(ValidationIssue(
            row_index=1,
            field_name="patient_id",
            error_type=ValidationErrorType.INVALID_PATIENT_ID,
            error_message="患者ID格式异常",
            severity="warning"
        ))

        empty_issues = report.get_issues_by_type(ValidationErrorType.EMPTY_VALUE)
        assert len(empty_issues) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
