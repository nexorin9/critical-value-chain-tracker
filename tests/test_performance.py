"""
性能测试模块
测试大数据量场景下的性能表现
"""

import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from src.data_loader import (
    CSVLoader,
    ChunkedDataLoader,
    estimate_file_size_category,
    get_recommended_chunk_size,
)
from src.chain_builder import ChainBuilder


def generate_large_dataset(num_records: int, num_depts: int = 5) -> tuple:
    """
    生成大规模测试数据

    Args:
        num_records: 危急值记录数量
        num_depts: 科室数量

    Returns:
        (危急值 DataFrame, 确认 DataFrame)
    """
    depts = [f"科室{i}" for i in range(num_depts)]
    test_items = ["血钾", "血钠", "血糖", "白细胞", "血小板"]
    critical_values = ["3.0", "130", "2.5", "2.0", "50"]

    base_time = datetime.now() - timedelta(days=7)

    # 生成危急值数据
    cv_data = {
        "patient_id": [f"P{i:06d}" for i in range(num_records)],
        "patient_name": [f"患者{i}" for i in range(num_records)],
        "test_item": [test_items[i % len(test_items)] for i in range(num_records)],
        "critical_value": [critical_values[i % len(critical_values)] for i in range(num_records)],
        "unit": ["mmol/L"] * num_records,
        "reference_range": ["3.5-5.5"] * num_records,
        "dept": [depts[i % num_depts] for i in range(num_records)],
        "dept_code": [f"D{i%num_depts:03d}" for i in range(num_records)],
        "specimen_type": ["血液"] * num_records,
        "order_no": [f"ORD{i:08d}" for i in range(num_records)],
        "report_time": [base_time + timedelta(minutes=i) for i in range(num_records)],
        "lab_code": ["LAB001"] * num_records,
        "lab_operator": ["操作员A"] * num_records,
    }
    cv_df = pd.DataFrame(cv_data)

    # 生成确认数据（约70%有确认）
    confirm_rate = 0.7
    num_confirms = int(num_records * confirm_rate)
    # 随机选择确认记录的索引
    import random
    random.seed(42)  # 可重复性
    confirm_indices = sorted(random.sample(range(num_records), num_confirms))

    cf_data = {
        "patient_id": [cv_data["patient_id"][i] for i in confirm_indices],
        "test_item": [cv_data["test_item"][i] for i in confirm_indices],
        "critical_value": [cv_data["critical_value"][i] for i in confirm_indices],
        "report_time": [cv_data["report_time"][i] for i in confirm_indices],
        "confirmer": [f"确认人{i%10}" for i in range(len(confirm_indices))],
        "confirmer_role": ["医生"] * len(confirm_indices),
        "confirm_time": [cv_data["report_time"][i] + timedelta(minutes=(i % 60) + 1) for i in confirm_indices],
        "confirm_method": ["电话"] * len(confirm_indices),
        "dept": [cv_data["dept"][i] for i in confirm_indices],
        "dept_code": [cv_data["dept_code"][i] for i in confirm_indices],
        "action_taken": ["已处理"] * len(confirm_indices),
        "notes": [""] * len(confirm_indices),
    }
    cf_df = pd.DataFrame(cf_data)

    return cv_df, cf_df


def save_to_csv(cv_df: pd.DataFrame, cf_df: pd.DataFrame, cv_path: Path, cf_path: Path):
    """保存 DataFrame 到 CSV 文件"""
    cv_df.to_csv(cv_path, index=False, encoding="utf-8")
    cf_df.to_csv(cf_path, index=False, encoding="utf-8")


class TestDataLoaderPerformance:
    """数据加载器性能测试"""

    def test_estimate_file_size_category(self, tmp_path):
        """测试文件大小估算"""
        # 创建测试文件
        test_file = tmp_path / "test.csv"
        # 创建一个较大的文件
        df = pd.DataFrame({
            "patient_id": [f"P{i:06d}" for i in range(50000)],
            "patient_name": [f"患者{i}" for i in range(50000)],
            "test_item": ["血钾"] * 50000,
            "critical_value": ["3.0"] * 50000,
            "dept": ["心内科"] * 50000,
            "report_time": [datetime.now().isoformat()] * 50000,
        })
        df.to_csv(test_file, index=False)

        category = estimate_file_size_category(test_file)
        # 50000 行应该属于 medium 或 large 类别
        assert category in ("medium", "large")

    def test_get_recommended_chunk_size(self, tmp_path):
        """测试推荐分块大小"""
        test_file = tmp_path / "test.csv"
        df = pd.DataFrame({"a": range(100000)})
        df.to_csv(test_file, index=False)

        chunk_size = get_recommended_chunk_size(test_file)
        assert chunk_size >= 10000


class TestChunkedDataLoader:
    """分块数据加载器测试"""

    def test_chunked_loading(self, tmp_path):
        """测试分块加载功能"""
        # 创建测试文件
        cv_file = tmp_path / "critical_values.csv"
        cf_file = tmp_path / "confirmations.csv"

        cv_df, cf_df = generate_large_dataset(5000)
        save_to_csv(cv_df, cf_df, cv_file, cf_file)

        # 使用 ChunkedDataLoader
        loader = ChunkedDataLoader(chunk_size=1000)
        all_cv_events = []
        all_cf_events = []

        for cv_chunk in loader.load_chunked_critical_values(cv_file):
            all_cv_events.extend(cv_chunk)

        for cf_chunk in loader.load_chunked_confirmations(cf_file):
            all_cf_events.extend(cf_chunk)

        assert len(all_cv_events) == 5000
        assert len(all_cf_events) > 0


class TestChainBuilderPerformance:
    """链路构建器性能测试"""

    def test_small_dataset_performance(self):
        """测试小数据集（< 1万条）性能"""
        cv_df, cf_df = generate_large_dataset(5000)

        # 转换为事件对象
        from src.models import CriticalValueEvent, ConfirmationEvent

        cv_events = [
            CriticalValueEvent(
                patient_id=row.patient_id,
                patient_name=row.patient_name,
                test_item=row.test_item,
                critical_value=row.critical_value,
                unit=row.unit,
                reference_range=row.reference_range,
                dept=row.dept,
                dept_code=row.dept_code,
                specimen_type=row.specimen_type,
                order_no=row.order_no,
                report_time=row.report_time,
                lab_code=row.lab_code,
                lab_operator=row.lab_operator,
            )
            for row in cv_df.itertuples()
        ]

        cf_events = [
            ConfirmationEvent(
                patient_id=row.patient_id,
                test_item=row.test_item,
                critical_value=row.critical_value,
                report_time=row.report_time,
                confirmer=row.confirmer,
                confirmer_role=row.confirmer_role,
                confirm_time=row.confirm_time,
                confirm_method=row.confirm_method,
                dept=row.dept,
                dept_code=row.dept_code,
                action_taken=row.action_taken,
                notes=row.notes,
            )
            for row in cf_df.itertuples()
        ]

        builder = ChainBuilder()

        # 测试标准方法
        start_time = time.time()
        chains = builder.build_chains(cv_events, cf_events)
        standard_duration = time.time() - start_time

        assert len(chains) == 5000
        print(f"\n小数据集 (5000条) - 标准方法: {standard_duration:.3f}s")

    def test_large_dataset_standard_method(self):
        """测试大数据集（10万条）标准方法性能"""
        cv_df, cf_df = generate_large_dataset(100000, num_depts=10)

        from src.models import CriticalValueEvent, ConfirmationEvent

        cv_events = [
            CriticalValueEvent(
                patient_id=str(row.patient_id),
                patient_name=str(row.patient_name),
                test_item=str(row.test_item),
                critical_value=str(row.critical_value),
                unit=str(row.unit),
                reference_range=str(row.reference_range),
                dept=str(row.dept),
                dept_code=str(row.dept_code),
                specimen_type=str(row.specimen_type),
                order_no=str(row.order_no),
                report_time=row.report_time,
                lab_code=str(row.lab_code),
                lab_operator=str(row.lab_operator),
            )
            for row in cv_df.itertuples()
        ]

        cf_events = [
            ConfirmationEvent(
                patient_id=str(row.patient_id),
                test_item=str(row.test_item),
                critical_value=str(row.critical_value),
                report_time=row.report_time,
                confirmer=str(row.confirmer),
                confirmer_role=str(row.confirmer_role),
                confirm_time=row.confirm_time,
                confirm_method=str(row.confirm_method),
                dept=str(row.dept),
                dept_code=str(row.dept_code),
                action_taken=str(row.action_taken),
                notes=str(row.notes),
            )
            for row in cf_df.itertuples()
        ]

        builder = ChainBuilder()

        start_time = time.time()
        chains = builder.build_chains(cv_events, cf_events)
        duration = time.time() - start_time

        assert len(chains) == 100000
        print(f"\n大数据集 (100000条) - 标准方法: {duration:.3f}s")

    def test_large_dataset_optimized_method(self):
        """测试大数据集（10万条）优化方法性能"""
        cv_df, cf_df = generate_large_dataset(100000, num_depts=10)

        from src.models import CriticalValueEvent, ConfirmationEvent

        cv_events = [
            CriticalValueEvent(
                patient_id=str(row.patient_id),
                patient_name=str(row.patient_name),
                test_item=str(row.test_item),
                critical_value=str(row.critical_value),
                unit=str(row.unit),
                reference_range=str(row.reference_range),
                dept=str(row.dept),
                dept_code=str(row.dept_code),
                specimen_type=str(row.specimen_type),
                order_no=str(row.order_no),
                report_time=row.report_time,
                lab_code=str(row.lab_code),
                lab_operator=str(row.lab_operator),
            )
            for row in cv_df.itertuples()
        ]

        cf_events = [
            ConfirmationEvent(
                patient_id=str(row.patient_id),
                test_item=str(row.test_item),
                critical_value=str(row.critical_value),
                report_time=row.report_time,
                confirmer=str(row.confirmer),
                confirmer_role=str(row.confirmer_role),
                confirm_time=row.confirm_time,
                confirm_method=str(row.confirm_method),
                dept=str(row.dept),
                dept_code=str(row.dept_code),
                action_taken=str(row.action_taken),
                notes=str(row.notes),
            )
            for row in cf_df.itertuples()
        ]

        builder = ChainBuilder()

        start_time = time.time()
        chains = builder.build_chains_optimized(cv_events, cf_events)
        duration = time.time() - start_time

        assert len(chains) == 100000
        print(f"\n大数据集 (100000条) - 优化方法: {duration:.3f}s")

    def test_comparison_standard_vs_optimized(self):
        """对比标准方法和优化方法的性能

        注：对于中小规模数据集，标准方法（基于字典）通常比 pandas 版本更快。
        pandas 版本的优势在于与 pandas 生态集成，而非纯性能。
        """
        # 使用较小的数据集以便快速比较
        cv_df, cf_df = generate_large_dataset(20000, num_depts=5)

        from src.models import CriticalValueEvent, ConfirmationEvent

        cv_events = [
            CriticalValueEvent(
                patient_id=str(row.patient_id),
                patient_name=str(row.patient_name),
                test_item=str(row.test_item),
                critical_value=str(row.critical_value),
                unit=str(row.unit),
                reference_range=str(row.reference_range),
                dept=str(row.dept),
                dept_code=str(row.dept_code),
                specimen_type=str(row.specimen_type),
                order_no=str(row.order_no),
                report_time=row.report_time,
                lab_code=str(row.lab_code),
                lab_operator=str(row.lab_operator),
            )
            for row in cv_df.itertuples()
        ]

        cf_events = [
            ConfirmationEvent(
                patient_id=str(row.patient_id),
                test_item=str(row.test_item),
                critical_value=str(row.critical_value),
                report_time=row.report_time,
                confirmer=str(row.confirmer),
                confirmer_role=str(row.confirmer_role),
                confirm_time=row.confirm_time,
                confirm_method=str(row.confirm_method),
                dept=str(row.dept),
                dept_code=str(row.dept_code),
                action_taken=str(row.action_taken),
                notes=str(row.notes),
            )
            for row in cf_df.itertuples()
        ]

        builder = ChainBuilder()

        # 标准方法
        start_time = time.time()
        chains_standard = builder.build_chains(cv_events, cf_events)
        standard_duration = time.time() - start_time

        # 优化方法（pandas-based）
        start_time = time.time()
        chains_optimized = builder.build_chains_optimized(cv_events, cf_events)
        optimized_duration = time.time() - start_time

        print(f"\n性能对比 (20000条):")
        print(f"  标准方法 (字典映射): {standard_duration:.3f}s")
        print(f"  pandas 方法: {optimized_duration:.3f}s")
        print(f"  结论: {'标准方法更快' if standard_duration < optimized_duration else 'pandas方法更快'}")

        # 两种方法结果应该一致
        assert len(chains_standard) == len(chains_optimized)


class TestMemoryUsage:
    """内存使用测试"""

    def test_chunked_loader_memory_efficiency(self, tmp_path):
        """测试分块加载的内存效率"""
        # 创建大文件
        cv_file = tmp_path / "large_critical.csv"
        cf_file = tmp_path / "large_confirm.csv"

        cv_df, cf_df = generate_large_dataset(50000)
        save_to_csv(cv_df, cf_df, cv_file, cf_file)

        loader = ChunkedDataLoader(chunk_size=5000)

        # 验证分块加载工作正常
        chunk_count = 0
        total_events = 0
        for cv_chunk in loader.load_chunked_critical_values(cv_file):
            chunk_count += 1
            total_events += len(cv_chunk)

        assert chunk_count > 0
        assert total_events == 50000
        print(f"\n分块加载: {chunk_count} 个块, 每块 ~5000 条")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])