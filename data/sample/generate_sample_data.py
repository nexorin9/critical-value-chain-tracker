"""
生成示例数据
3个科室（心内科、急诊科、ICU）× 5天 × 每科每天10条记录
包含正常确认、超时未确认、断链等混合场景
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

# 配置
DEPARTMENTS = [
    {"name": "心内科", "code": "DEPT_001", "overrides_threshold": True},
    {"name": "急诊科", "code": "DEPT_002", "overrides_threshold": True},
    {"name": "ICU", "code": "DEPT_003", "overrides_threshold": True},
]

TEST_ITEMS = [
    {"name": "血钾", "code": "K", "unit": "mmol/L", "ref": "3.5-5.3", "critical_low": "2.5", "critical_high": "6.5"},
    {"name": "血钠", "code": "NA", "unit": "mmol/L", "ref": "136-145", "critical_low": "120", "critical_high": "160"},
    {"name": "血糖", "code": "GLU", "unit": "mmol/L", "ref": "3.9-6.1", "critical_low": "2.8", "critical_high": "22.2"},
    {"name": "白细胞", "code": "WBC", "unit": "10^9/L", "ref": "4-10", "critical_low": "2.0", "critical_high": "30.0"},
    {"name": "血小板", "code": "PLT", "unit": "10^9/L", "ref": "100-300", "critical_low": "30", "critical_high": "800"},
    {"name": "血红蛋白", "code": "HGB", "unit": "g/L", "ref": "120-160", "critical_low": "60", "critical_high": "200"},
    {"name": "肌钙蛋白", "code": "TNT", "unit": "ng/mL", "ref": "<0.01", "critical_low": "", "critical_high": "0.5"},
    {"name": "D-二聚体", "code": "DDI", "unit": "mg/L", "ref": "<0.5", "critical_low": "", "critical_high": "5.0"},
]

CONFIRM_METHODS = ["电话", "当面", "系统推送", "短信"]
CONFIRMER_ROLES = ["主治医师", "住院医师", "值班护士", "技师"]
ACTIONS = ["已复查", "已处理", "已通知医生", "已调整用药", "持续监测"]
LAB_OPERATORS = ["张检验", "李检验", "王检验", "赵检验"]

# 时间范围：5天
START_DATE = datetime(2026, 3, 23)  # 周一
DAYS = 5

def random_time(base_date, hour_range=(8, 18)):
    """生成随机时间"""
    day_offset = random.randint(0, DAYS - 1)
    hour = random.randint(hour_range[0], hour_range[1])
    minute = random.randint(0, 59)
    second = random.randint(0, 59)
    return base_date + timedelta(days=day_offset, hours=hour, minutes=minute, seconds=second)

def generate_critical_values():
    """生成危急值记录"""
    records = []
    record_id = 1

    for dept in DEPARTMENTS:
        for day in range(DAYS):
            for _ in range(10):  # 每科每天10条
                test_item = random.choice(TEST_ITEMS)
                report_time = random_time(START_DATE + timedelta(days=day))

                # 随机生成危急值（低值或高值）
                if test_item["critical_low"] and random.random() < 0.4:
                    critical_value = test_item["critical_low"]
                    value_type = "低"
                elif test_item["critical_high"]:
                    critical_value = test_item["critical_high"]
                    value_type = "高"
                else:
                    critical_value = test_item["critical_high"]
                    value_type = "高"

                record = {
                    "record_id": f"CV{record_id:05d}",
                    "patient_id": f"P{random.randint(100000, 999999)}",
                    "patient_name": f"患者{random.randint(1, 999)}",
                    "test_item": test_item["name"],
                    "test_item_code": test_item["code"],
                    "critical_value": critical_value,
                    "value_type": value_type,
                    "unit": test_item["unit"],
                    "reference_range": test_item["ref"],
                    "dept": dept["name"],
                    "dept_code": dept["code"],
                    "specimen_type": random.choice(["血液", "尿液", "血清"]),
                    "order_no": f"ORD{random.randint(100000, 999999)}",
                    "report_time": report_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "lab_code": f"LIS{dept['code'][-3:]}",
                    "lab_operator": random.choice(LAB_OPERATORS),
                }
                records.append(record)
                record_id += 1

    return records

def generate_confirmations(critical_values):
    """根据危急值记录生成确认记录（部分缺失=断链）"""
    confirmations = []
    confirm_id = 1

    for cv in critical_values:
        # 40%的概率断链（无确认）
        if random.random() < 0.4:
            continue

        report_time = datetime.strptime(cv["report_time"], "%Y-%m-%d %H:%M:%S")

        # 根据科室确定响应时间分布
        dept = cv["dept"]
        if dept == "ICU":
            # ICU响应快，大部分在5分钟内
            confirm_delay = random.expovariate(1/3)  # 平均3分钟
        elif dept == "急诊科":
            # 急诊中等
            confirm_delay = random.expovariate(1/8)  # 平均8分钟
        else:
            # 心内科稍慢
            confirm_delay = random.expovariate(1/12)  # 平均12分钟

        confirm_time = report_time + timedelta(minutes=confirm_delay)

        # 15%概率虽已确认但超时
        is_timeout = random.random() < 0.15

        if is_timeout:
            # 超时：确认时间超过30分钟
            confirm_time = report_time + timedelta(minutes=random.randint(35, 120))

        confirmer_role = random.choice(CONFIRMER_ROLES)
        confirmer_name = f"{confirmer_role}{random.randint(1, 20)}"

        confirmation = {
            "confirm_id": f"CF{confirm_id:05d}",
            "record_id": cv["record_id"],  # 关联危急值记录
            "patient_id": cv["patient_id"],
            "test_item": cv["test_item"],
            "test_item_code": cv["test_item_code"],
            "critical_value": cv["critical_value"],
            "report_time": cv["report_time"],
            "confirmer": confirmer_name,
            "confirmer_role": confirmer_role,
            "confirm_time": confirm_time.strftime("%Y-%m-%d %H:%M:%S"),
            "confirm_method": random.choice(CONFIRM_METHODS),
            "dept": cv["dept"],
            "dept_code": cv["dept_code"],
            "action_taken": random.choice(ACTIONS),
            "is_timeout": is_timeout,
            "notes": "超时未及时处理" if is_timeout else "",
        }
        confirmations.append(confirmation)
        confirm_id += 1

    return confirmations

def write_csv(filename, fieldnames, data):
    """写入CSV文件"""
    with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)

def main():
    output_dir = Path(__file__).parent

    # 生成数据
    print("生成危急值记录...")
    critical_values = generate_critical_values()
    print(f"生成 {len(critical_values)} 条危急值记录")

    print("生成确认记录...")
    confirmations = generate_confirmations(critical_values)
    print(f"生成 {len(confirmations)} 条确认记录（断链率约40%，超时率约15%）")

    # 危急值字段
    cv_fields = [
        "record_id", "patient_id", "patient_name", "test_item", "test_item_code",
        "critical_value", "value_type", "unit", "reference_range",
        "dept", "dept_code", "specimen_type", "order_no",
        "report_time", "lab_code", "lab_operator"
    ]

    # 确认字段
    cf_fields = [
        "confirm_id", "record_id", "patient_id", "test_item", "test_item_code",
        "critical_value", "report_time",
        "confirmer", "confirmer_role", "confirm_time", "confirm_method",
        "dept", "dept_code", "action_taken", "is_timeout", "notes"
    ]

    # 写入文件
    cv_file = output_dir / "lab_critical_values.csv"
    cf_file = output_dir / "his_confirmations.csv"

    write_csv(cv_file, cv_fields, critical_values)
    write_csv(cf_file, cf_fields, confirmations)

    print(f"\n数据已生成:")
    print(f"  危急值日志: {cv_file}")
    print(f"  HIS确认记录: {cf_file}")

    # 统计信息
    print(f"\n=== 数据统计 ===")
    for dept in DEPARTMENTS:
        dept_cv = [c for c in critical_values if c["dept"] == dept["name"]]
        dept_cf = [c for c in confirmations if c["dept"] == dept["name"]]
        broken = len(dept_cv) - len(dept_cf)
        print(f"{dept['name']}: {len(dept_cv)}条危急值, {len(dept_cf)}条确认, 断链{broken}条")

if __name__ == "__main__":
    main()