# 定时任务脚本

本目录包含用于日常质控数据上报的定时任务脚本。

## run_analysis.py

危急值链路追踪定时任务脚本，支持自动发现最新数据目录、分析指定日期范围、生成汇总报告。

### 功能特性

- 自动发现最新数据目录（按日期命名）
- 支持指定日期或日期范围分析
- 自动生成 HTML 报告、CSV 导出、Excel 统计
- 多日分析自动生成汇总报告
- 支持 cron 调度

### 使用方法

```bash
# 进入项目目录
cd critical-value-chain-tracker

# 分析当天数据（自动发现数据目录）
python scripts/run_analysis.py

# 分析最近7天数据
python scripts/run_analysis.py --days 7

# 分析指定日期
python scripts/run_analysis.py --date 2026-03-25

# 指定数据目录
python scripts/run_analysis.py --data-dir ./data --days 3

# 指定输出目录
python scripts/run_analysis.py -o ./daily_reports

# 仅生成 HTML 报告
python scripts/run_analysis.py --format html

# 详细输出模式
python scripts/run_analysis.py -v
```

### 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-d, --data-dir` | 数据目录路径 | config.py 中的 DATA_DIR |
| `-o, --output` | 输出目录 | ./reports |
| `-D, --date` | 指定分析日期（YYYY-MM-DD） | 当天 |
| `--days` | 分析最近N天数据 | 1 |
| `-f, --format` | 输出格式：cli/html/both | both |
| `-v, --verbose` | 详细输出模式 | False |
| `--latest` | 自动发现最新数据目录 | False |

### Cron 调度示例

#### 每天早上8点运行危急值分析

```bash
# 编辑 crontab
crontab -e

# 添加以下行（每天8点运行，结果输出到 reports/YYYYMMDD/）
0 8 * * * cd /path/to/critical-value-chain-tracker && python scripts/run_analysis.py -o ./reports/$(date +\%Y\%m\%d) >> logs/cron.log 2>&1
```

#### 每周一早上8点生成上周汇总报告

```bash
# 每周一8点运行，分析最近7天数据
0 8 * * 1 cd /path/to/critical-value-chain-tracker && python scripts/run_analysis.py --days 7 -o ./reports/weekly_$(date +\%Y\%m\%d) >> logs/cron_weekly.log 2>&1
```

#### 每月1号生成上月汇总

```bash
# 每月1号0点运行，分析上月全月数据
0 0 1 * * cd /path/to/critical-value-chain-tracker && python scripts/run_analysis.py --days $(cal $(date +\%m) $(date +\%Y) | awk 'NF-2{print $NF}') -o ./reports/monthly_$(date +\%Y\%m) >> logs/cron_monthly.log 2>&1
```

### 输出目录结构

```
reports/
├── 20260325/              # 每日报告目录
│   ├── report.html        # HTML 详细报告
│   ├── chains.csv         # 链路详情 CSV
│   └── statistics.xlsx    # 统计 Excel
├── 20260326/
│   └── ...
└── summary_20260325_20260331.html  # 多日汇总报告
```

### 日志配置

建议将 cron 任务的输出重定向到日志文件：

```bash
# 创建 logs 目录
mkdir -p logs

# 将输出追加到日志文件
python scripts/run_analysis.py >> logs/cron.log 2>&1
```

### 常见问题

**Q: 数据目录找不到？**
A: 确保数据目录包含以日期命名的子目录（如 `data/2026-03-25/`），或使用 `--data-dir` 指定正确路径。

**Q: 如何分析历史数据？**
A: 使用 `--date` 参数指定具体日期：
```bash
python scripts/run_analysis.py --date 2026-03-20
```

**Q: 多日汇总报告包含哪些内容？**
A: 汇总报告包含所有分析日期的链路数据合并统计，以及各维度的同比环比分析。
