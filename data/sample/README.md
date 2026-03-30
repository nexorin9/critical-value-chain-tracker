# 示例数据说明

本目录包含危急值链路追踪系统的示例数据，用于测试和演示。

## 数据概述

- **时间范围**：2026-03-23 至 2026-03-27（5天，周一至周五）
- **科室**：心内科(DEPT_001)、急诊科(DEPT_002)、ICU(DEPT_003)
- **每科每天**：10条危急值记录
- **总计**：150条危急值记录，~90条确认记录

## 文件说明

### lab_critical_values.csv（检验系统危急值日志）

| 字段 | 类型 | 说明 |
|------|------|------|
| record_id | string | 记录唯一ID，格式：CV00001 |
| patient_id | string | 患者ID，格式：Pxxxxxx |
| patient_name | string | 患者姓名 |
| test_item | string | 检验项目名称 |
| test_item_code | string | 检验项目编码 |
| critical_value | string | 危急值数值 |
| value_type | string | 危急值类型：高/低 |
| unit | string | 单位 |
| reference_range | string | 参考范围 |
| dept | string | 科室名称 |
| dept_code | string | 科室编码 |
| specimen_type | string | 标本类型：血液/尿液/血清 |
| order_no | string | 检验单号 |
| report_time | datetime | 报告时间（危急值发出时间） |
| lab_code | string | 检验系统编码 |
| lab_operator | string | 检验操作员 |

### his_confirmations.csv（HIS确认记录）

| 字段 | 类型 | 说明 |
|------|------|------|
| confirm_id | string | 确认记录ID，格式：CF00001 |
| record_id | string | 关联的危急值记录ID |
| patient_id | string | 患者ID |
| test_item | string | 检验项目名称 |
| test_item_code | string | 检验项目编码 |
| critical_value | string | 危急值数值 |
| report_time | datetime | 原危急值报告时间 |
| confirmer | string | 确认人姓名 |
| confirmer_role | string | 确认人角色：主治医师/住院医师/值班护士/技师 |
| confirm_time | datetime | 确认时间 |
| confirm_method | string | 确认方式：电话/当面/系统推送/短信 |
| dept | string | 确认科室 |
| dept_code | string | 科室编码 |
| action_taken | string | 已采取行动 |
| is_timeout | boolean | 是否超时（确认时间>30分钟） |
| notes | string | 备注 |

## 数据特征

### 断链率
约40%的危急值记录无对应确认记录（模拟真实场景中的确认遗漏）

### 超时率
约15%的已确认记录存在超时情况（确认时间超过30分钟阈值）

### 响应时间分布
- **ICU**：平均响应时间最短（约3分钟）
- **急诊科**：平均响应时间中等（约8分钟）
- **心内科**：平均响应时间稍长（约12分钟）

## 使用方法

```bash
# 使用示例数据分析
python -m src.cli --data-dir data/sample --format both --output output/

# 重新生成示例数据
python data/sample/generate_sample_data.py
```

## 注意事项

- 示例数据为模拟数据，仅供测试使用
- 患者姓名和ID为随机生成，不对应真实患者
- 时间范围为2026年3月，与当前日期无关