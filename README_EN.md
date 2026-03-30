# Critical Value Chain Tracker

## Project Overview

Extract critical value push logs from the laboratory information system and HIS acknowledgment timestamps, construct a complete chain diagram for each critical value from issuance to acknowledgment, identify departments/time slots/disease types with the lowest acknowledgment rates, and generate quality control improvement recommendations.

## Core Features

- **Data Ingestion**: Supports reading critical value logs and acknowledgment records from CSV/Excel/JSON, with directory batch reading support
- **Chain Construction**: Uses patient ID + lab item + critical value timestamp as the correlation key to build a complete chain state machine
- **Breakpoint Detection**: Sets response time thresholds by department/lab item/time slot, detects threshold-exceeding breakpoints and marks severity levels
- **Statistical Analysis**: Aggregates critical value acknowledgment rates, average response times, and timeout rates by department/lab item/time slot/weekday
- **Visual Report**: CLI-friendly output + HTML visualization reports (chain timeline, heatmaps, bar charts)
- **Export Function**: Supports exporting chain details to CSV and statistical summaries to Excel

## Chain State Machine

```
PENDING → NOTIFIED → ACKNOWLEDGED → HANDLED
```

- **PENDING**: Critical value issued, awaiting notification
- **NOTIFIED**: Notified to responsible department/physician
- **ACKNOWLEDGED**: Responsible physician has received and acknowledged
- **HANDLED**: Clinical handling completed

## Standard Response Times

| State Transition | Standard Duration |
|-----------------|-------------------|
| PENDING → NOTIFIED | ≤ 5 minutes |
| NOTIFIED → ACKNOWLEDGED | ≤ 15 minutes |
| ACKNOWLEDGED → HANDLED | ≤ 30 minutes |

## Installation

```bash
# Clone the project
git clone <repository-url>
cd critical-value-chain-tracker

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt
```

## Usage Examples

### CLI Basic Usage

```bash
# Run with sample data
python -m src.main --data-dir data/sample --format cli

# Generate HTML report
python -m src.main --data-dir data/sample --format html --output reports/

# Department filter
python -m src.main --data-dir data/sample --dept 心内科 --format both

# Custom threshold configuration
python -m src.main --data-dir data/sample --threshold-config config.yaml --format cli

# Use main config file (includes department/threshold/field mappings)
python -m src.main --data-dir data/sample --config config.yaml --format cli

# Verbose mode (show debug info)
python -m src.main --data-dir data/sample --verbose --format cli

# Specify log level
python -m src.main --data-dir data/sample --log-level DEBUG --format cli

# Export chain details as CSV
python -m src.main --data-dir data/sample --export data/sample/chains.csv --export-format csv

# Export statistical summary as Excel
python -m src.main --data-dir data/sample --export data/sample/stats.xlsx --export-format excel
```

### CLI Parameter Reference

| Parameter | Description |
|-----------|-------------|
| `--data-dir` | Data directory path (containing critical value logs and acknowledgment records) |
| `--format` | Output format: `cli` / `html` / `both` |
| `--output` | HTML report output directory |
| `--dept` | Department name filter (exact match supported) |
| `--threshold-config` | YAML threshold config file path (threshold overrides only) |
| `--config` | YAML main config file path (complete config with departments/thresholds/field mappings) |
| `--verbose` | Verbose mode, show debug info |
| `--log-level` | Log level: `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `--export` | Export file path |
| `--export-format` | Export format: `csv` / `excel` |

## Configuration

Supports configuration via `.env` file, `config.yaml` main config file, or `--config` CLI parameter:

### Using --config Parameter

```bash
# Use default config file (config.yaml)
python -m src.cli --data-dir data/sample --config config.yaml

# Use custom config file
python -m src.cli --data-dir data/sample --config my_config.yaml
```

### Configuration File Format (config.yaml)

See `config.example.yaml` in the project root for a complete `config.yaml` example.

```yaml
# config.yaml example
thresholds:
  notified: 5        # minutes
  acknowledged: 15    # minutes
  handled: 30        # minutes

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

### Department Threshold Overrides

Different response time thresholds can be set for different departments:

```yaml
departments:
  - name: 心内科
    thresholds:
      notified: 3      # Cardiology requires faster notification
      acknowledged: 10
      handled: 20

  - name: ICU
    thresholds:
      notified: 1      # ICU requires immediate response
      acknowledged: 3
      handled: 10
```

### Lab Item Threshold Overrides

Separate thresholds can be set for specific lab items:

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

### Field Mapping Configuration

If field names in your data files differ from the system defaults, configure field mappings in `config.yaml`:

```yaml
field_mappings:
  lab_critical_values:
    patient_id: Patient ID field name
    alert_time: Critical value timestamp field name
    dept: Department field name
  his_confirmations:
    patient_id: Patient ID field name
    alert_time: Related timestamp field name
    confirm_time: Confirmation timestamp field name
```

### Switching Between Multiple Configurations

Create multiple config files for different hospital campuses or departments:

```bash
# Use Hospital A config
python -m src.cli --data-dir data/sample --config config_hospital_a.yaml

# Use Hospital B config
python -m src.cli --data-dir data/sample --config config_hospital_b.yaml
```

### Configuration Priority

Config loading priority (highest to lowest):

1. Config file specified by `--config` CLI parameter
2. Environment variable configuration
3. Default values in `config.py`

## Output Description

### CLI Output

- Critical value chain table (color-coded by severity)
- Department acknowledgment rate statistics
- Timeout warning messages
- Response time distribution

### HTML Report

- Chain timeline visualization (SVG)
- Department acknowledgment rate heatmap
- Time slot distribution bar chart
- Responsive layout (mobile-friendly)

## Data Format

### Laboratory Critical Value Log (lab_critical_values.csv)

| Field | Description |
|-------|-------------|
| patient_id | Patient ID |
| patient_name | Patient Name |
| dept | Department |
| lab_item | Lab Item |
| critical_value | Critical Value |
| unit | Unit |
| reference_range | Reference Range |
| alert_time | Critical Value Issued Time |
| doctor | Attending Physician |

### HIS Acknowledgment Records (his_confirmations.csv)

| Field | Description |
|-------|-------------|
| patient_id | Patient ID |
| lab_item | Lab Item |
| alert_time | Critical Value Issued Time (correlation key) |
| confirmer | Acknowledging Person |
| confirmer_role | Acknowledging Person Role |
| confirm_time | Confirmation Time |
| confirm_method | Confirmation Method |
| chain_status | Chain Status |

## Project Structure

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

## FAQ

**Q: What if my data format differs from the example?**
A: Use the field mapping configuration feature to specify field correspondences in `config.yaml`.

**Q: How to handle large datasets (>100,000 records)?**
A: The program uses pandas chunk reading for large files, automatically processing in batches to avoid memory overflow.

**Q: How to customize department thresholds?**
A: Configure individual thresholds for each department under the `departments` node in `config.yaml`.

**Q: How to run tests?**
A: Use pytest to run the complete test suite:
```bash
pytest tests/ -v
```

**Q: How does performance scale with large data volumes?**
A: The project has specific optimizations for large datasets (>100,000 records):
- Uses pandas chunk reading to avoid loading all data into memory at once
- Chain construction provides `build_chains_optimized()` method using vectorized operations for better performance
- Automatically recommends appropriate chunk_size based on file size

**Q: How to enable performance optimization mode?**
A: For large datasets (>100,000 records), use `ChunkedDataLoader` for chunked file reading to avoid memory issues. Chain construction uses the standard `build_chains()` method (based on dictionary mapping), which performs better on medium and small scale data.

**Q: How to set up scheduled tasks for automatic report generation?**
A: Use the `scripts/run_analysis.py` script, which supports cron scheduling:
```bash
# Add to crontab (run at 8am daily)
0 8 * * * /path/to/venv/bin/python /path/to/project/scripts/run_analysis.py
```

**Q: Where are log files located?**
A: Logs are written to the `logs/` directory by default, rotated by date. Log level can be controlled via the `--log-level` parameter.

**Q: What to do if data validation fails?**
A: The program automatically validates data format before analysis. The validation report is displayed in CLI output, including specific missing fields or format error information.

## Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/test_data_loader.py -v

# Run with coverage report
pytest tests/ --cov=src --cov-report=html
```

## Scheduled Tasks

The project provides `scripts/run_analysis.py` for scheduled tasks:

```python
# scripts/run_analysis.py usage
# - Automatically discovers the latest date data directory under data/
# - Automatically infers date range
# - Generates today's report to the output/ directory
```

Crontab example:
```bash
# Run analysis at 8am daily
0 8 * * * cd /path/to/project && python scripts/run_analysis.py --output /path/to/reports

# Run every hour
0 * * * * cd /path/to/project && python scripts/run_analysis.py --output /path/to/reports
```

## Performance Optimization

### Large Dataset Support

The project has specific performance optimizations for large datasets (>100,000 records):

| Data Scale | Estimated File Size | Recommended chunk_size |
|------------|--------------------|----------------------|
| Small (< 10k rows) | < 2MB | 10,000 |
| Medium (10-100k rows) | 2-20MB | 20,000 |
| Large (100-500k rows) | 20-100MB | 50,000 |
| Extra Large (> 500k rows) | > 100MB | 100,000 |

### Core Optimization Techniques

1. **pandas Chunk Reading**
   - Uses `ChunkedDataLoader` class for chunked loading
   - Avoids loading large files into memory all at once
   - Automatically identifies file size and recommends appropriate chunk_size

2. **Efficient Chain Construction Algorithm**
   - `ChainBuilder.build_chains()` uses dictionary mapping with O(1) lookup complexity
   - For medium/small scale datasets (<500k records), the standard method outperforms pandas vectorization
   - Acknowledgment events are sorted by time, supporting time window exact matching

3. **Memory-Friendly Processing**
   - Processes data in batches instead of loading all at once
   - Supports incremental chain construction

### Performance Testing

The project includes `tests/test_performance.py` performance test suite:

```bash
# Run performance tests
pytest tests/test_performance.py -v -s

# Test contents
- test_small_dataset_performance: Small dataset (< 10k records) performance benchmark
- test_large_dataset_standard_method: Large dataset standard method
- test_large_dataset_optimized_method: Large dataset optimized method comparison
- test_comparison_standard_vs_optimized: Standard vs optimized method comparison
```

### Memory Optimization Configuration

Adjust chunk_size based on server configuration:

```python
from src.data_loader import ChunkedDataLoader, get_recommended_chunk_size

# Auto recommended
chunk_size = get_recommended_chunk_size("data/large_file.csv")

# Manual specification (recommended to reduce in memory-constrained environments)
loader = ChunkedDataLoader(chunk_size=5000)
```

## License

MIT License
