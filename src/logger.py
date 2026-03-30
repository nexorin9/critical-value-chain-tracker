"""
结构化日志模块
支持 DEBUG/INFO/WARNING/ERROR 四级日志
日志按日期切割，写入 logs/ 目录
"""

import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional


# 全局日志级别映射
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
}

# 默认日志目录
DEFAULT_LOG_DIR = Path("logs")
# 默认日志级别
DEFAULT_LOG_LEVEL = "INFO"


class DateRotatingFileHandler(logging.FileHandler):
    """
    按日期切割的日志处理器
    每天生成一个新的日志文件
    """

    def __init__(self, log_dir: Path, base_filename: str = "app.log"):
        """
        初始化日期切割文件处理器

        Args:
            log_dir: 日志目录
            base_filename: 基础文件名（不含扩展名）
        """
        self.log_dir = log_dir
        self.base_filename = base_filename
        # 确保目录存在
        self.log_dir.mkdir(parents=True, exist_ok=True)
        # 计算当前日期的文件名
        self.current_date = datetime.now().strftime("%Y-%m-%d")
        filename = self._get_filename()
        super().__init__(filename, encoding="utf-8")

    def _get_filename(self) -> Path:
        """获取当前日期的日志文件路径"""
        return self.log_dir / f"{self.base_filename}.{self.current_date}.log"

    def emit(self, record: logging.LogRecord):
        """
        覆写 emit 方法，在新的一天自动切换文件
        """
        current_date = datetime.now().strftime("%Y-%m-%d")
        if current_date != self.current_date:
            # 日期改变，关闭旧文件，切换到新文件
            self.current_date = current_date
            self.close()
            self.baseFilename = str(self._get_filename())
            self.stream = open(self.baseFilename, mode="a", encoding="utf-8")
        super().emit(record)


def setup_logger(
    name: str = "critical_value_tracker",
    log_level: str = DEFAULT_LOG_LEVEL,
    log_dir: Path = DEFAULT_LOG_DIR,
    console_output: bool = True,
) -> logging.Logger:
    """
    配置并返回日志记录器

    Args:
        name: 日志记录器名称
        log_level: 日志级别 (DEBUG/INFO/WARNING/ERROR)
        log_dir: 日志目录
        console_output: 是否同时输出到控制台

    Returns:
        配置好的日志记录器
    """
    logger = logging.getLogger(name)

    # 避免重复配置
    if logger.handlers:
        return logger

    # 设置日志级别
    level = LOG_LEVELS.get(log_level.upper(), logging.INFO)
    logger.setLevel(level)

    # 日志格式
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 文件处理器（按日期切割）
    file_handler = DateRotatingFileHandler(log_dir, base_filename="critical_value_tracker")
    file_handler.setLevel(logging.DEBUG)  # 文件记录所有级别
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 控制台处理器（可选）
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    return logger


def get_logger(name: str = "critical_value_tracker") -> logging.Logger:
    """
    获取已配置的日志记录器

    Args:
        name: 日志记录器名称

    Returns:
        日志记录器
    """
    return logging.getLogger(name)


class LogContext:
    """
    日志上下文管理器
    用于在代码块执行期间设置临时日志级别
    """

    def __init__(self, logger: logging.Logger, level: str = "INFO"):
        self.logger = logger
        self.new_level = LOG_LEVELS.get(level.upper(), logging.INFO)
        self.old_level = None

    def __enter__(self):
        self.old_level = self.logger.level
        self.logger.setLevel(self.new_level)
        return self.logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.logger.setLevel(self.old_level)
        return False
