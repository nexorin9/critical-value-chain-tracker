"""配置文件：读取环境变量和配置项"""
import os
from pathlib import Path
from typing import Optional, Dict, Any
from dotenv import load_dotenv

# 尝试导入 PyYAML
try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False

# 加载 .env 文件
load_dotenv()

# 项目根目录
PROJECT_ROOT = Path(__file__).parent

# 数据目录
DATA_DIR = os.getenv("DATA_DIR", "./data")
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")

# 日志配置
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_DIR = PROJECT_ROOT / "logs"

# 响应阈值配置（分钟）
THRESHOLDS = {
    "NOTIFIED": int(os.getenv("THRESHOLD_NOTIFIED", "5")),
    "ACKNOWLEDGED": int(os.getenv("THRESHOLD_ACKNOWLEDGED", "15")),
    "HANDLED": int(os.getenv("THRESHOLD_HANDLED", "30")),
}

# 科室配置
DEPARTMENTS = os.getenv("DEPARTMENTS", "心内科,急诊科,ICU").split(",")

# 语言设置
LANG = os.getenv("LANG", "zh_CN")

# 链路状态
CHAIN_STATUS = {
    "PENDING": "待处理",
    "NOTIFIED": "已通知",
    "ACKNOWLEDGED": "已确认",
    "HANDLED": "已处理",
}

# 严重等级
SEVERITY_LEVELS = {
    "WARNING": "警告",
    "SERIOUS": "严重",
    "CRITICAL": "危急",
}

# 全局配置缓存
_config_cache: Dict[str, Any] = {}
_config_cache_loaded: bool = False


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """
    加载 YAML 配置文件

    Args:
        config_path: 配置文件路径（YAML格式）

    Returns:
        配置字典
    """
    global _config_cache, _config_cache_loaded

    if _config_cache_loaded and not config_path:
        return _config_cache

    config_data: Dict[str, Any] = {}

    if config_path and os.path.exists(config_path):
        if not YAML_AVAILABLE:
            raise ImportError("PyYAML 未安装，请运行: pip install pyyaml")

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_data = yaml.safe_load(f) or {}
            _config_cache = config_data
            _config_cache_loaded = True
        except Exception as e:
            raise ValueError(f"配置文件加载失败: {e}")

    return config_data


def get_threshold(dept: str = None, item: str = None) -> dict:
    """获取科室/项目的响应阈值配置"""
    # 目前返回全局阈值，后续可扩展为按科室/项目配置
    return THRESHOLDS.copy()


def get_departments_from_config(config_path: Optional[str] = None) -> list:
    """
    从配置文件获取科室列表

    Args:
        config_path: 配置文件路径

    Returns:
        科室列表
    """
    if not config_path or not os.path.exists(config_path):
        return DEPARTMENTS

    config_data = load_config(config_path)
    departments = config_data.get("departments", [])

    if departments:
        return [d.get("name", d) if isinstance(d, dict) else d for d in departments]

    return DEPARTMENTS


def get_thresholds_from_config(config_path: Optional[str] = None) -> dict:
    """
    从配置文件获取阈值配置

    Args:
        config_path: 配置文件路径

    Returns:
        阈值配置字典
    """
    if not config_path or not os.path.exists(config_path):
        return THRESHOLDS

    config_data = load_config(config_path)

    # 获取全局阈值
    thresholds = config_data.get("thresholds", {})
    result = {
        "NOTIFIED": thresholds.get("notified", thresholds.get("NOTIFIED", 5)),
        "ACKNOWLEDGED": thresholds.get("acknowledged", thresholds.get("ACKNOWLEDGED", 15)),
        "HANDLED": thresholds.get("handled", thresholds.get("HANDLED", 30)),
    }

    return result


def get_field_mappings_from_config(config_path: Optional[str] = None) -> Optional[dict]:
    """
    从配置文件获取字段映射配置

    Args:
        config_path: 配置文件路径

    Returns:
        字段映射配置字典
    """
    if not config_path or not os.path.exists(config_path):
        return None

    config_data = load_config(config_path)
    return config_data.get("field_mappings", None)


def get_dept_thresholds_from_config(config_path: Optional[str] = None) -> dict:
    """
    从配置文件获取科室维度的阈值覆盖

    Args:
        config_path: 配置文件路径

    Returns:
        科室阈值覆盖字典 {科室名: {阈值配置}}
    """
    if not config_path or not os.path.exists(config_path):
        return {}

    config_data = load_config(config_path)
    dept_overrides = config_data.get("dept_overrides", {})

    # 支持 departments 节点下的 thresholds 配置
    departments = config_data.get("departments", [])
    for dept in departments:
        if isinstance(dept, dict) and "name" in dept:
            name = dept["name"]
            if "thresholds" in dept:
                dept_overrides[name] = dept["thresholds"]

    return dept_overrides


def get_item_thresholds_from_config(config_path: Optional[str] = None) -> dict:
    """
    从配置文件获取检验项目维度的阈值覆盖

    Args:
        config_path: 配置文件路径

    Returns:
        检验项目阈值覆盖字典
    """
    if not config_path or not os.path.exists(config_path):
        return {}

    config_data = load_config(config_path)
    return config_data.get("item_overrides", {})


def ensure_dirs():
    """确保必要的目录存在"""
    for dir_path in [DATA_DIR, OUTPUT_DIR, LOG_DIR]:
        Path(dir_path).mkdir(parents=True, exist_ok=True)


def clear_config_cache():
    """清除配置缓存"""
    global _config_cache, _config_cache_loaded
    _config_cache = {}
    _config_cache_loaded = False
