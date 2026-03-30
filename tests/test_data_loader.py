"""
数据加载器单元测试
"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from src.data_loader import (
    CSVLoader,
    ExcelLoader,
    JSONLoader,
    DirectoryLoader,
    DataLoader,
    DataLoaderError,
    load_from_yaml_config,
)
from src.models import (
    CriticalValueEvent,
    ConfirmationEvent,
    DataFieldMapping,
)


class TestCSVLoader:
    """CSV 加载器测试"""

    def setup_method(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = CSVLoader()

    def teardown_method(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_load_critical_values(self):
        """测试加载危急值 CSV"""
        csv_content = """record_id,patient_id,patient_name,test_item,test_item_code,critical_value,value_type,unit,reference_range,dept,dept_code,specimen_type,order_no,report_time,lab_code,lab_operator
CV001,P1001,张三,血糖,GLU,2.8,低,mmol/L,3.9-6.1,心内科,DEPT_001,血液,ORD001,2026-03-24 09:00:00,LIS001,李检验"""

        file_path = Path(self.temp_dir) / "critical_values.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        events = self.loader.load(file_path, "critical_value")

        assert len(events) == 1
        assert isinstance(events[0], CriticalValueEvent)
        assert events[0].patient_id == "P1001"
        assert events[0].patient_name == "张三"
        assert events[0].test_item == "血糖"
        assert events[0].critical_value == "2.8"
        assert events[0].dept == "心内科"

    def test_load_confirmations(self):
        """测试加载确认 CSV"""
        csv_content = """confirm_id,record_id,patient_id,test_item,test_item_code,critical_value,report_time,confirmer,confirmer_role,confirm_time,confirm_method,dept,dept_code,action_taken,is_timeout,notes
CF001,CV001,P1001,血糖,GLU,2.8,2026-03-24 09:00:00,王医生,住院医师,2026-03-24 09:10:00,电话,心内科,DEPT_001,已处理,False,"""

        file_path = Path(self.temp_dir) / "confirmations.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        events = self.loader.load(file_path, "confirmation")

        assert len(events) == 1
        assert isinstance(events[0], ConfirmationEvent)
        assert events[0].patient_id == "P1001"
        assert events[0].confirmer == "王医生"
        assert events[0].confirmer_role == "住院医师"

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        with pytest.raises(DataLoaderError, match="文件不存在"):
            self.loader.load(Path(self.temp_dir) / "nonexistent.csv", "critical_value")

    def test_load_empty_file(self):
        """测试加载空文件"""
        file_path = Path(self.temp_dir) / "empty.csv"
        file_path.write_text("", encoding="utf-8")

        with pytest.raises(DataLoaderError, match="文件为空"):
            self.loader.load(file_path, "critical_value")

    def test_load_with_custom_field_mapping(self):
        """测试自定义字段映射"""
        csv_content = """id,姓名,检验项目,危急值,科室,科室编码,报告时间
P1001,张三,血糖,2.8,心内科,DEPT_001,2026-03-24 09:00:00"""

        file_path = Path(self.temp_dir) / "custom.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        mapping = DataFieldMapping(
            cv_patient_id="id",
            cv_patient_name="姓名",
            cv_test_item="检验项目",
            cv_critical_value="危急值",
            cv_dept="科室",
            cv_dept_code="科室编码",
            cv_report_time="报告时间",
        )

        loader = CSVLoader(mapping)
        events = loader.load(file_path, "critical_value")

        assert len(events) == 1
        assert events[0].patient_id == "P1001"
        assert events[0].patient_name == "张三"


class TestExcelLoader:
    """Excel 加载器测试"""

    def setup_method(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = ExcelLoader()

    def teardown_method(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_load_excel_critical_values(self):
        """测试加载 Excel 危急值文件"""
        # 创建测试数据
        df = pd.DataFrame({
            "record_id": ["CV001"],
            "patient_id": ["P1001"],
            "patient_name": ["张三"],
            "test_item": ["血糖"],
            "test_item_code": ["GLU"],
            "critical_value": ["2.8"],
            "value_type": ["低"],
            "unit": ["mmol/L"],
            "reference_range": ["3.9-6.1"],
            "dept": ["心内科"],
            "dept_code": ["DEPT_001"],
            "specimen_type": ["血液"],
            "order_no": ["ORD001"],
            "report_time": ["2026-03-24 09:00:00"],
            "lab_code": ["LIS001"],
            "lab_operator": ["李检验"],
        })

        file_path = Path(self.temp_dir) / "critical_values.xlsx"
        df.to_excel(file_path, index=False, engine="openpyxl")

        events = self.loader.load(file_path, "critical_value")

        assert len(events) == 1
        assert events[0].patient_id == "P1001"


class TestJSONLoader:
    """JSON 加载器测试"""

    def setup_method(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = JSONLoader()

    def teardown_method(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_load_json_critical_values(self):
        """测试加载 JSON 危急值文件"""
        data = [{
            "patient_id": "P1001",
            "patient_name": "张三",
            "test_item": "血糖",
            "critical_value": "2.8",
            "dept": "心内科",
            "dept_code": "DEPT_001",
            "report_time": "2026-03-24 09:00:00",
        }]

        file_path = Path(self.temp_dir) / "critical_values.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

        events = self.loader.load(file_path, "critical_value")

        assert len(events) == 1
        assert events[0].patient_id == "P1001"

    def test_load_json_with_wrapper(self):
        """测试加载包装格式的 JSON"""
        data = {
            "critical_values": [{
                "patient_id": "P1001",
                "patient_name": "张三",
                "test_item": "血糖",
                "critical_value": "2.8",
                "dept": "心内科",
                "dept_code": "DEPT_001",
                "report_time": "2026-03-24 09:00:00",
            }]
        }

        file_path = Path(self.temp_dir) / "critical_values_wrapper.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

        events = self.loader.load(file_path, "critical_value")

        assert len(events) == 1
        assert events[0].patient_id == "P1001"


class TestDirectoryLoader:
    """目录批量加载器测试"""

    def setup_method(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = DirectoryLoader()

    def teardown_method(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_load_from_directory(self):
        """测试从目录批量加载"""
        # 创建危急值 CSV
        cv_content = """record_id,patient_id,patient_name,test_item,test_item_code,critical_value,value_type,unit,reference_range,dept,dept_code,specimen_type,order_no,report_time,lab_code,lab_operator
CV001,P1001,张三,血糖,GLU,2.8,低,mmol/L,3.9-6.1,心内科,DEPT_001,血液,ORD001,2026-03-24 09:00:00,LIS001,李检验"""

        cv_path = Path(self.temp_dir) / "critical_values.csv"
        cv_path.write_text(cv_content, encoding="utf-8")

        # 创建确认 CSV
        cf_content = """confirm_id,record_id,patient_id,test_item,test_item_code,critical_value,report_time,confirmer,confirmer_role,confirm_time,confirm_method,dept,dept_code,action_taken,is_timeout,notes
CF001,CV001,P1001,血糖,GLU,2.8,2026-03-24 09:00:00,王医生,住院医师,2026-03-24 09:10:00,电话,心内科,DEPT_001,已处理,False,"""

        cf_path = Path(self.temp_dir) / "confirmations.csv"
        cf_path.write_text(cf_content, encoding="utf-8")

        cv_events, cf_events = self.loader.load_from_directory(self.temp_dir)

        assert len(cv_events) == 1
        assert len(cf_events) == 1
        assert cv_events[0].patient_id == "P1001"
        assert cf_events[0].confirmer == "王医生"


class TestDataLoader:
    """主数据加载器测试"""

    def setup_method(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = DataLoader()

    def teardown_method(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_load_critical_values_from_csv(self):
        """测试从 CSV 加载危急值"""
        csv_content = """record_id,patient_id,patient_name,test_item,test_item_code,critical_value,value_type,unit,reference_range,dept,dept_code,specimen_type,order_no,report_time,lab_code,lab_operator
CV001,P1001,张三,血糖,GLU,2.8,低,mmol/L,3.9-6.1,心内科,DEPT_001,血液,ORD001,2026-03-24 09:00:00,LIS001,李检验"""

        file_path = Path(self.temp_dir) / "critical_values.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        events = self.loader.load_critical_values(file_path)

        assert len(events) == 1
        assert events[0].patient_id == "P1001"

    def test_load_critical_values_from_directory(self):
        """测试从目录加载危急值"""
        csv_content = """record_id,patient_id,patient_name,test_item,test_item_code,critical_value,value_type,unit,reference_range,dept,dept_code,specimen_type,order_no,report_time,lab_code,lab_operator
CV001,P1001,张三,血糖,GLU,2.8,低,mmol/L,3.9-6.1,心内科,DEPT_001,血液,ORD001,2026-03-24 09:00:00,LIS001,李检验"""

        file_path = Path(self.temp_dir) / "critical_values.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        events = self.loader.load_critical_values(self.temp_dir)

        assert len(events) == 1

    def test_load_all(self):
        """测试加载所有数据"""
        # 创建危急值 CSV
        cv_content = """record_id,patient_id,patient_name,test_item,test_item_code,critical_value,value_type,unit,reference_range,dept,dept_code,specimen_type,order_no,report_time,lab_code,lab_operator
CV001,P1001,张三,血糖,GLU,2.8,低,mmol/L,3.9-6.1,心内科,DEPT_001,血液,ORD001,2026-03-24 09:00:00,LIS001,李检验"""

        cv_path = Path(self.temp_dir) / "critical_values.csv"
        cv_path.write_text(cv_content, encoding="utf-8")

        # 创建确认 CSV
        cf_content = """confirm_id,record_id,patient_id,test_item,test_item_code,critical_value,report_time,confirmer,confirmer_role,confirm_time,confirm_method,dept,dept_code,action_taken,is_timeout,notes
CF001,CV001,P1001,血糖,GLU,2.8,2026-03-24 09:00:00,王医生,住院医师,2026-03-24 09:10:00,电话,心内科,DEPT_001,已处理,False,"""

        cf_path = Path(self.temp_dir) / "confirmations.csv"
        cf_path.write_text(cf_content, encoding="utf-8")

        cv_events, cf_events = self.loader.load_all(cv_path, cf_path)

        assert len(cv_events) == 1
        assert len(cf_events) == 1

    def test_set_field_mapping(self):
        """测试设置字段映射"""
        mapping = DataFieldMapping(
            cv_patient_id="custom_id",
            cv_patient_name="custom_name",
        )

        self.loader.set_field_mapping(mapping)

        assert self.loader.field_mapping.cv_patient_id == "custom_id"
        assert self.loader.csv_loader.field_mapping.cv_patient_id == "custom_id"


class TestDataLoaderIntegration:
    """数据加载器集成测试（使用样本数据）"""

    def setup_method(self):
        """测试前准备"""
        self.project_root = Path(__file__).parent.parent
        self.sample_dir = self.project_root / "data" / "sample"

    def test_load_sample_critical_values(self):
        """测试加载样本危急值数据"""
        if not self.sample_dir.exists():
            pytest.skip("样本数据目录不存在")

        loader = DataLoader()
        cv_path = self.sample_dir / "lab_critical_values.csv"

        if not cv_path.exists():
            pytest.skip("样本危急值文件不存在")

        events = loader.load_critical_values(cv_path)

        assert len(events) > 0
        assert all(isinstance(e, CriticalValueEvent) for e in events)

    def test_load_sample_confirmations(self):
        """测试加载样本确认数据"""
        if not self.sample_dir.exists():
            pytest.skip("样本数据目录不存在")

        loader = DataLoader()
        cf_path = self.sample_dir / "his_confirmations.csv"

        if not cf_path.exists():
            pytest.skip("样本确认文件不存在")

        events = loader.load_confirmations(cf_path)

        assert len(events) > 0
        assert all(isinstance(e, ConfirmationEvent) for e in events)

    def test_load_sample_all(self):
        """测试加载所有样本数据"""
        if not self.sample_dir.exists():
            pytest.skip("样本数据目录不存在")

        loader = DataLoader()
        cv_path = self.sample_dir / "lab_critical_values.csv"
        cf_path = self.sample_dir / "his_confirmations.csv"

        if not cv_path.exists() or not cf_path.exists():
            pytest.skip("样本数据文件不存在")

        cv_events, cf_events = loader.load_all(cv_path, cf_path)

        assert len(cv_events) > 0
        assert len(cf_events) > 0
