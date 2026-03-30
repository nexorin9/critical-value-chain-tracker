# Critical Value Chain Tracker（危急值传播链路追踪器）

## 项目简介

提取检验系统危急值推送日志和HIS确认时间戳，构建每个危急值从发出到确认的完整链路图，识别确认率最低的科室/时段/疾病类型，生成质控整改建议。

## 核心功能

- **数据接入**：支持从 CSV/Excel/JSON 读取危急值日志和确认记录，支持目录批量读取
- **链路构建**：以患者ID+检验项目+危急值时间为关联键，构建完整链路状态机
- **断点检测**：按科室/检验项目/时段设定响应时长阈值，检测超阈断点并标记严重等级
- **统计分析**：按科室/检验项目/时段/星期聚合危急值确认率、平均响应时长、超时率
- **可视化报告**：CLI 友好输出 + HTML 可视化报告（链路时间轴、热力图、柱状图）
- **导出功能**：支持导出链路详情CSV和统计汇总Excel

## 链路状态机

```
PENDING → NOTIFIED → ACKNOWLEDGED → HANDLED
```

- **PENDING**：危急值发出，待通知
- **NOTIFIED**：已通知到责任科室/医师
- **ACKNOWLEDGED**：责任医师已接收确认
- **HANDLED**：临床处理完成

## 标准响应时长

| 状态转换 | 标准时长 |
|---------|---------|
| PENDING → NOTIFIED | ≤ 5 分钟 |
| NOTIFIED → ACKNOWLEDGED | ≤ 15 分钟 |
| ACKNOWLEDGED → HANDLED | ≤ 30 分钟 |

## 安装步骤

```bash
# 克隆项目
git clone <repository-url>
cd critical-value-chain-tracker

# 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 安装依赖
pip install -r requirements.txt
```

## 使用示例

### CLI 基本用法

```bash
# 使用示例数据运行
python -m src.main --data-dir data/sample --format cli

# 生成 HTML 报告
python -m src.main --data-dir data/sample --format html --output reports/

# 科室过滤
python -m src.main --data-dir data/sample --dept 心内科 --format both

# 自定义阈值配置
python -m src.main --data-dir data/sample --threshold-config config.yaml --format cli

# 使用主配置文件（含科室/阈值/字段映射）
python -m src.main --data-dir data/sample --config config.yaml --format cli

# 详细模式（显示调试信息）
python -m src.main --data-dir data/sample --verbose --format cli

# 指定日志级别
python -m src.main --data-dir data/sample --log-level DEBUG --format cli

# 导出链路详情为 CSV
python -m src.main --data-dir data/sample --export data/sample/chains.csv --export-format csv

# 导出统计汇总为 Excel
python -m src.main --data-dir data/sample --export data/sample/stats.xlsx --export-format excel
```

### CLI 参数说明

| 参数 | 说明 |
|------|------|
| `--data-dir` | 数据目录路径（包含危急值日志和确认记录） |
| `--format` | 输出格式：`cli` / `html` / `both` |
| `--output` | HTML 报告输出目录 |
| `--dept` | 科室名称过滤（支持精确匹配） |
| `--threshold-config` | YAML 阈值配置文件路径（仅包含阈值覆盖） |
| `--config` | YAML 主配置文件路径（含科室/阈值/字段映射等完整配置） |
| `--verbose` | 详细模式，显示调试信息 |
| `--log-level` | 日志级别：`DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `--export` | 导出文件路径 |
| `--export-format` | 导出格式：`csv` / `excel` |

### 配置说明

支持通过 `.env` 文件、`config.yaml` 主配置文件或 `--config` CLI 参数配置：

### 使用 --config 参数

```bash
# 使用默认配置文件（config.yaml）
python -m src.cli --data-dir data/sample --config config.yaml

# 使用自定义配置文件
python -m src.cli --data-dir data/sample --config my_config.yaml
```

### 配置文件格式 (config.yaml)

完整的 `config.yaml` 配置文件示例请参考项目根目录的 `config.example.yaml`。

```yaml
# config.yaml 示例
thresholds:
  notified: 5        # 分钟
  acknowledged: 15    # 分钟
  handled: 30        # 分钟

departments:
  - name: 心内科
    thresholds:
      notified: 3
      acknowledged: 10
      handled: 20

  - name: 急诊科
    thresholds:
      notified: 2
      acknowledged: 5
      handled: 15

item_overrides:
  血钾:
    notified: 2
    acknowledged: 5
    handled: 10
```

### 科室阈值覆盖

可以为不同科室设置不同的响应时长阈值：

```yaml
departments:
  - name: 心内科
    thresholds:
      notified: 3      # 心内科要求更快的通知速度
      acknowledged: 10
      handled: 20

  - name: ICU
    thresholds:
      notified: 1      # ICU 要求即时响应
      acknowledged: 3
      handled: 10
```

### 检验项目阈值覆盖

可以为特定检验项目设置单独的阈值：

```yaml
item_overrides:
  血钾:
    notified: 2
    acknowledged: 5
    handled: 10

  血糖:
    notified: 3
    acknowledged: 10
    handled: 15
```

### 字段映射配置

如果数据文件的字段名与系统默认不一致，可在 `config.yaml` 中配置字段映射：

```yaml
field_mappings:
  lab_critical_values:
    patient_id: 患者ID字段名
    alert_time: 危急值时间字段名
    dept: 科室字段名
  his_confirmations:
    patient_id: 患者ID字段名
    alert_time: 关联时间字段名
    confirm_time: 确认时间字段名
```

### 多套配置切换

可以创建多套配置文件，用于不同院区或不同科室的质控：

```bash
# 使用院区A配置
python -m src.cli --data-dir data/sample --config config_hospital_a.yaml

# 使用院区B配置
python -m src.cli --data-dir data/sample --config config_hospital_b.yaml
```

### 配置优先级

配置加载优先级（从高到低）：

1. `--config` CLI 参数指定的配置文件
2. 环境变量配置
3. `config.py` 中的默认值

## 输出说明

### CLI 输出

- 危急值链路表格（颜色区分危急程度）
- 科室确认率统计
- 超时告警信息
- 响应时长分布

### HTML 报告

- 链路时间轴可视化（SVG）
- 科室确认率热力图
- 时段分布柱状图
- 响应式布局（支持手机端查看）

## 数据格式

### 检验系统危急值日志（lab_critical_values.csv）

| 字段 | 说明 |
|------|------|
| patient_id | 患者ID |
| patient_name | 患者姓名 |
| dept | 科室 |
| lab_item | 检验项目 |
| critical_value | 危急值 |
| unit | 单位 |
| reference_range | 参考范围 |
| alert_time | 危急值发出时间 |
| doctor | 主诊医师 |

### HIS 确认记录（his_confirmations.csv）

| 字段 | 说明 |
|------|------|
| patient_id | 患者ID |
| lab_item | 检验项目 |
| alert_time | 危急值发出时间（关联键） |
| confirmer | 确认人 |
| confirmer_role | 确认人角色 |
| confirm_time | 确认时间 |
| confirm_method | 确认方式 |
| chain_status | 链路状态 |

## 目录结构

```
critical-value-chain-tracker/
├── README.md
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
├── config.py
├── config.example.yaml
├── .env.example
├── data/
│   └── sample/
│       ├── lab_critical_values.csv
│       └── his_confirmations.csv
├── templates/
│   └── report.html
├── src/
│   ├── __init__.py
│   ├── models.py
│   ├── data_loader.py
│   ├── chain_builder.py
│   ├── breakpoint_detector.py
│   ├── statistics.py
│   ├── validators.py
│   ├── logger.py
│   ├── main.py
│   ├── cli.py
│   ├── formatters/
│   │   ├── __init__.py
│   │   ├── cli_formatter.py
│   │   └── html_formatter.py
│   └── exporters/
│       ├── __init__.py
│       ├── csv_exporter.py
│       └── excel_exporter.py
├── scripts/
│   └── run_analysis.py
└── tests/
    ├── test_data_loader.py
    ├── test_chain_builder.py
    ├── test_breakpoint_detector.py
    ├── test_statistics.py
    ├── test_cli_integration.py
    ├── test_chain_integration.py
    └── test_validators.py
```

## 常见问题

**Q: 数据格式与示例不一致怎么办？**
A: 使用字段映射配置功能，在 `config.yaml` 中指定字段对应关系。

**Q: 如何处理大量数据（>10万条）？**
A: 程序使用 pandas chunk 读取大文件，自动分批处理避免内存溢出。

**Q: 科室阈值如何自定义？**
A: 在 `config.yaml` 的 `departments` 节点下为每个科室单独配置阈值。

**Q: 如何运行测试？**
A: 使用 pytest 运行完整测试套件：
```bash
pytest tests/ -v
```

**Q: 大数据量场景下性能如何？**
A: 项目针对 >10万条记录的大数据量场景做了专项优化：
- 使用 pandas chunk 分块读取，避免一次性加载全量数据到内存
- 链路构建提供 `build_chains_optimized()` 方法，使用向量化操作提升性能
- 根据文件大小自动推荐合适的 chunk_size

**Q: 如何启用性能优化模式？**
A: 对于大数据量（>10万条），使用 `ChunkedDataLoader` 分块读取文件以避免内存问题。链路构建使用标准 `build_chains()` 方法（基于字典映射），它在中小规模数据上性能更优。

**Q: 如何设置定时任务自动生成报告？**
A: 使用 `scripts/run_analysis.py` 脚本，支持 cron 调度：
```bash
# 添加到 crontab（每天早上8点运行）
0 8 * * * /path/to/venv/bin/python /path/to/project/scripts/run_analysis.py
```

**Q: 日志文件在哪里查看？**
A: 日志默认写入 `logs/` 目录，按日期切割。日志级别可通过 `--log-level` 参数控制。

**Q: 数据校验失败怎么办？**
A: 程序会在分析前自动校验数据格式，校验报告会在 CLI 输出中显示，包含具体缺失字段或格式错误信息。

## 运行测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定测试文件
pytest tests/test_data_loader.py -v

# 运行并生成覆盖率报告
pytest tests/ --cov=src --cov-report=html
```

## 定时任务

项目提供 `scripts/run_analysis.py` 脚本用于定时任务：

```python
# scripts/run_analysis.py 用法
# - 自动发现 data/ 下最新日期的数据目录
# - 自动推断日期范围
# - 生成当天报告到 output/ 目录
```

创建定时任务示例：
```bash
# 每天早上8点运行分析
0 8 * * * cd /path/to/project && python scripts/run_analysis.py --output /path/to/reports

# 每小时运行一次
0 * * * * cd /path/to/project && python scripts/run_analysis.py --output /path/to/reports
```

## 性能优化

### 大数据量支持

项目针对大数据量场景（>10万条记录）做了专项性能优化：

| 数据量级 | 文件大小估算 | 推荐 chunk_size |
|---------|-------------|----------------|
| 小 (< 1万行) | < 2MB | 10,000 |
| 中 (1-10万行) | 2-20MB | 20,000 |
| 大 (10-50万行) | 20-100MB | 50,000 |
| 超大 (> 50万行) | > 100MB | 100,000 |

### 核心优化技术

1. **pandas chunk 分块读取**
   - 使用 `ChunkedDataLoader` 类进行分块加载
   - 避免一次性加载大文件到内存
   - 自动识别文件大小并推荐合适的 chunk_size

2. **高效链路构建算法**
   - `ChainBuilder.build_chains()` 使用字典映射，O(1) 查找复杂度
   - 对于中小规模数据集（<50万条），标准方法性能优于 pandas 向量化方法
   - 确认事件按时间排序，支持时间窗口精确匹配

3. **内存友好处理**
   - 分批次处理数据，而非全量加载
   - 支持增量式链路构建

### 性能测试

项目包含 `tests/test_performance.py` 性能测试套件：

```bash
# 运行性能测试
pytest tests/test_performance.py -v -s

# 测试内容
- test_small_dataset_performance: 小数据集 (< 1万条) 性能基准
- test_large_dataset_standard_method: 大数据集标准方法
- test_large_dataset_optimized_method: 大数据量优化方法对比
- test_comparison_standard_vs_optimized: 标准 vs 优化方法对比
```

### 内存优化配置

可根据服务器配置调整 chunk_size：

```python
from src.data_loader import ChunkedDataLoader, get_recommended_chunk_size

# 自动推荐
chunk_size = get_recommended_chunk_size("data/large_file.csv")

# 手动指定（内存受限环境建议减小）
loader = ChunkedDataLoader(chunk_size=5000)
```

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
