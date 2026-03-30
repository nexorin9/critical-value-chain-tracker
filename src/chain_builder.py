"""
危急值链路构建引擎
将危急值发出事件和确认事件串联为完整链路
支持断链检测和状态推断
"""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import pandas as pd

from .models import (
    CriticalValueEvent,
    ConfirmationEvent,
    ChainLink,
    ChainStatus,
    SeverityLevel,
)


class ChainBuilderError(Exception):
    """链路构建异常"""
    pass


class ChainBuildWarning:
    """链路构建警告信息"""
    def __init__(self):
        self.broken_chains: int = 0
        self.invalid_confirmations: int = 0
        self.time_window_mismatches: int = 0
        self.parsing_errors: int = 0

    def add_broken_chain(self):
        self.broken_chains += 1

    def add_invalid_confirmation(self):
        self.invalid_confirmations += 1

    def add_time_window_mismatch(self):
        self.time_window_mismatches += 1

    def add_parsing_error(self):
        self.parsing_errors += 1

    def summary(self) -> dict:
        return {
            "broken_chains": self.broken_chains,
            "invalid_confirmations": self.invalid_confirmations,
            "time_window_mismatches": self.time_window_mismatches,
            "parsing_errors": self.parsing_errors,
        }


class ChainBuilder:
    """
    链路构建器
    以患者ID+检验项目+危急值时间为关联键，将发出事件和确认事件串联为链路
    """

    def __init__(self, time_window_minutes: int = 60):
        """
        初始化链路构建器

        Args:
            time_window_minutes: 时间窗口（分钟），用于匹配危急值和确认事件
                                 超过此时间窗口的确认视为无效或断链
        """
        self.time_window_minutes = time_window_minutes
        self.warning = ChainBuildWarning()

    def build_chains(
        self,
        critical_value_events: List[CriticalValueEvent],
        confirmation_events: List[ConfirmationEvent]
    ) -> List[ChainLink]:
        """
        构建完整链路

        Args:
            critical_value_events: 危急值发出事件列表
            confirmation_events: 确认事件列表

        Returns:
            链路列表
        """
        if not critical_value_events:
            return []

        # 按关联键分组确认事件
        confirmation_map = self._build_confirmation_map(confirmation_events)

        # 构建链路
        chains = []
        for cv_event in critical_value_events:
            chain = self._build_single_chain(cv_event, confirmation_map)
            chains.append(chain)

        return chains

    def build_chains_optimized(
        self,
        critical_value_events: List[CriticalValueEvent],
        confirmation_events: List[ConfirmationEvent]
    ) -> List[ChainLink]:
        """
        优化版链路构建（使用 pandas DataFrame 操作）

        注意：对于中小规模数据集（<50万条），标准方法 build_chains()
        通常更快。build_chains_optimized() 主要优化场景是：
        - 数据已经在 pandas DataFrame 格式中（避免转换开销）
        - 需要与 pandas 生态其他工具集成时

        大数据量的内存优化主要通过 ChunkedDataLoader 分块读取实现，
        而不是通过这个方法。

        Args:
            critical_value_events: 危急值发出事件列表
            confirmation_events: 确认事件列表

        Returns:
            链路列表
        """
        if not critical_value_events:
            return []

        # 使用 DataFrame 进行向量化处理
        cv_df = self._events_to_dataframe(critical_value_events, "cv")
        cf_df = self._events_to_dataframe(confirmation_events, "cf")

        if cv_df.empty:
            return []

        # 预处理确认事件：按关联键分组并排序
        cf_df = cf_df.sort_values("confirm_time")

        # 构建确认映射 (使用 pandas groupby)
        confirmation_groups = cf_df.groupby(["patient_id", "test_item", "report_time"])

        chains = []
        for _, cv_row in cv_df.iterrows():
            chain = self._build_chain_from_row(cv_row, confirmation_groups)
            chains.append(chain)

        return chains

    def _events_to_dataframe(
        self,
        events: List,
        prefix: str = "cv"
    ) -> pd.DataFrame:
        """
        将事件列表转换为 DataFrame

        Args:
            events: 事件列表
            prefix: 列名前缀

        Returns:
            DataFrame
        """
        if not events:
            return pd.DataFrame()

        data = []
        for event in events:
            if prefix == "cv":
                row = {
                    "patient_id": event.patient_id,
                    "patient_name": event.patient_name,
                    "test_item": event.test_item,
                    "critical_value": event.critical_value,
                    "dept": event.dept,
                    "dept_code": event.dept_code,
                    "report_time": event.report_time,
                    "lab_operator": event.lab_operator,
                    "order_no": event.order_no,
                    "lab_code": event.lab_code,
                }
            else:  # cf
                row = {
                    "patient_id": event.patient_id,
                    "test_item": event.test_item,
                    "critical_value": event.critical_value,
                    "report_time": event.report_time,
                    "confirmer": event.confirmer,
                    "confirmer_role": event.confirmer_role,
                    "confirm_time": event.confirm_time,
                    "confirm_method": event.confirm_method,
                    "dept": event.dept,
                    "dept_code": event.dept_code,
                    "action_taken": event.action_taken,
                    "notes": event.notes,
                }
            data.append(row)

        return pd.DataFrame(data)

    def _build_chain_from_row(
        self,
        cv_row: pd.Series,
        confirmation_groups
    ) -> ChainLink:
        """
        从 DataFrame 行构建链路

        Args:
            cv_row: 危急值 DataFrame 行
            confirmation_groups: 确认事件分组

        Returns:
            链路对象
        """
        key = (cv_row["patient_id"], cv_row["test_item"], cv_row["report_time"])

        # 获取对应的确认事件
        try:
            confirmations_df = confirmation_groups.get_group(key)
        except KeyError:
            # 断链：无确认事件
            confirmations_df = pd.DataFrame()

        # 构建链路对象
        chain = ChainLink(
            patient_id=cv_row["patient_id"],
            patient_name=cv_row["patient_name"],
            test_item=cv_row["test_item"],
            critical_value=cv_row["critical_value"],
            dept=cv_row["dept"],
            dept_code=cv_row["dept_code"],
            report_time=cv_row["report_time"],
            lab_operator=cv_row["lab_operator"],
            order_no=cv_row["order_no"],
            lab_code=cv_row["lab_code"],
        )

        if confirmations_df.empty:
            # 断链
            chain = self._infer_broken_chain(chain, cv_row)
        else:
            # 有确认事件
            confirmations = self._df_to_confirmation_events(confirmations_df)
            chain = self._fill_confirmation(chain, confirmations, cv_row)

        return chain

    def _df_to_confirmation_events(self, df: pd.DataFrame) -> List[ConfirmationEvent]:
        """将 DataFrame 转换为 ConfirmationEvent 列表"""
        events = []
        for _, row in df.iterrows():
            event = ConfirmationEvent(
                patient_id=str(row["patient_id"]),
                test_item=str(row["test_item"]),
                critical_value=str(row["critical_value"]),
                report_time=row["report_time"],
                confirmer=str(row["confirmer"]),
                confirmer_role=str(row.get("confirmer_role", "")),
                confirm_time=row["confirm_time"],
                confirm_method=str(row.get("confirm_method", "")),
                dept=str(row["dept"]),
                dept_code=str(row["dept_code"]),
                action_taken=str(row.get("action_taken", "")),
                notes=str(row.get("notes", "")),
            )
            events.append(event)
        return events

    def _build_confirmation_map(
        self,
        confirmation_events: List[ConfirmationEvent]
    ) -> Dict[Tuple[str, str, datetime], List[ConfirmationEvent]]:
        """
        构建确认事件映射表
        以 (patient_id, test_item, report_time) 为键

        Args:
            confirmation_events: 确认事件列表

        Returns:
            映射表 {(patient_id, test_item, report_time): [确认事件列表]}
        """
        confirmation_map = defaultdict(list)

        for cf_event in confirmation_events:
            key = (cf_event.patient_id, cf_event.test_item, cf_event.report_time)
            confirmation_map[key].append(cf_event)

        # 按确认时间排序
        for key in confirmation_map:
            confirmation_map[key].sort(key=lambda x: x.confirm_time)

        return confirmation_map

    def _build_single_chain(
        self,
        cv_event: CriticalValueEvent,
        confirmation_map: Dict[Tuple[str, str, datetime], List[ConfirmationEvent]]
    ) -> ChainLink:
        """
        构建单条链路

        Args:
            cv_event: 危急值发出事件
            confirmation_map: 确认事件映射表

        Returns:
            链路对象
        """
        key = (cv_event.patient_id, cv_event.test_item, cv_event.report_time)

        # 获取该危急值对应的所有确认事件
        confirmations = confirmation_map.get(key, [])

        # 过滤出在时间窗口内的确认事件
        valid_confirmations = [
            cf for cf in confirmations
            if self._is_within_time_window(cv_event.report_time, cf.confirm_time)
        ]

        # 构建链路
        chain = ChainLink(
            patient_id=cv_event.patient_id,
            patient_name=cv_event.patient_name,
            test_item=cv_event.test_item,
            critical_value=cv_event.critical_value,
            dept=cv_event.dept,
            dept_code=cv_event.dept_code,
            report_time=cv_event.report_time,
            lab_operator=cv_event.lab_operator,
            order_no=cv_event.order_no,
            lab_code=cv_event.lab_code,
        )

        if not valid_confirmations:
            # 断链：无确认事件
            chain = self._infer_broken_chain(chain, cv_event)
        else:
            # 有确认事件，填充确认信息
            chain = self._fill_confirmation(chain, valid_confirmations, cv_event)

        return chain

    def _is_within_time_window(
        self,
        report_time: datetime,
        confirm_time: datetime
    ) -> bool:
        """
        判断确认时间是否在时间窗口内

        Args:
            report_time: 报告时间
            confirm_time: 确认时间

        Returns:
            是否在时间窗口内
        """
        time_diff = abs((confirm_time - report_time).total_seconds() / 60)
        return time_diff <= self.time_window_minutes

    def _infer_broken_chain(
        self,
        chain: ChainLink,
        cv_event_or_row
    ) -> ChainLink:
        """
        推断断链状态

        当只有发出事件没有确认事件时，推断链路状态

        Args:
            chain: 链路对象
            cv_event_or_row: 危急值发出事件或 DataFrame 行

        Returns:
            更新后的链路对象
        """
        # 标记为断链
        chain.status = ChainStatus.PENDING
        chain.severity = SeverityLevel.CRITICAL
        self.warning.add_broken_chain()

        # 获取 report_time（兼容两种类型）
        try:
            if isinstance(cv_event_or_row, pd.Series):
                report_time = cv_event_or_row["report_time"]
            else:
                report_time = cv_event_or_row.report_time

            # 计算总超时时长（从报告时间到现在）
            if report_time is not None:
                now = datetime.now()
                total_minutes = (now - report_time).total_seconds() / 60
                chain.total_time = total_minutes
                # 标记notes说明断链
                chain.notes = f"断链：自{report_time.strftime('%Y-%m-%d %H:%M')}发出后无确认记录"
            else:
                chain.total_time = None
                chain.notes = "断链：报告时间为空，无确认记录"
        except (AttributeError, TypeError, ValueError) as e:
            chain.total_time = None
            chain.notes = f"断链：计算时长时发生异常 - {str(e)}"

        return chain

    def _fill_confirmation(
        self,
        chain: ChainLink,
        confirmations: List[ConfirmationEvent],
        cv_event_or_row
    ) -> ChainLink:
        """
        填充确认信息

        Args:
            chain: 链路对象
            confirmations: 确认事件列表（已按时间排序）
            cv_event_or_row: 危急值发出事件或 DataFrame 行

        Returns:
            更新后的链路对象
        """
        if not confirmations:
            self.warning.add_invalid_confirmation()
            return chain

        # 获取 report_time（兼容两种类型）
        try:
            if isinstance(cv_event_or_row, pd.Series):
                report_time = cv_event_or_row["report_time"]
            else:
                report_time = cv_event_or_row.report_time
        except (AttributeError, KeyError) as e:
            self.warning.add_parsing_error()
            chain.notes = f"解析危急值时间失败: {str(e)}"
            return chain

        # 使用第一条确认事件作为主要确认信息
        try:
            first_confirm = confirmations[0]
            last_confirm = confirmations[-1]
        except (IndexError, TypeError) as e:
            self.warning.add_invalid_confirmation()
            chain.notes = f"确认事件解析失败: {str(e)}"
            return chain

        # 计算各阶段时长
        try:
            if first_confirm.confirm_time is None or report_time is None:
                time_to_notify = None
            else:
                time_to_notify = (first_confirm.confirm_time - report_time).total_seconds() / 60
        except (TypeError, ValueError, AttributeError) as e:
            time_to_notify = None
            self.warning.add_parsing_error()

        # 状态推断：根据确认情况推断链路状态
        if len(confirmations) == 1:
            # 只有一个确认事件：NOTIFIED 或 ACKNOWLEDGED
            if time_to_notify is not None and time_to_notify <= 5.0:
                chain.status = ChainStatus.NOTIFIED
            else:
                chain.status = ChainStatus.ACKNOWLEDGED
            chain.time_to_notify = time_to_notify
            chain.time_to_acknowledge = None
            chain.time_to_handle = None
        elif len(confirmations) >= 2:
            # 多个确认事件：可以推断更完整的状态
            try:
                second_confirm = confirmations[1]
                if first_confirm.confirm_time is not None and second_confirm.confirm_time is not None:
                    time_to_ack = (second_confirm.confirm_time - first_confirm.confirm_time).total_seconds() / 60
                else:
                    time_to_ack = None

                if time_to_notify is not None and time_to_ack is not None:
                    if time_to_notify <= 5.0 and time_to_ack <= 15.0:
                        chain.status = ChainStatus.ACKNOWLEDGED
                    else:
                        chain.status = ChainStatus.HANDLED
                else:
                    chain.status = ChainStatus.ACKNOWLEDGED

                chain.time_to_notify = time_to_notify
                chain.time_to_acknowledge = time_to_ack

                if len(confirmations) >= 3:
                    third_confirm = confirmations[2]
                    if second_confirm.confirm_time is not None and third_confirm.confirm_time is not None:
                        time_to_handle = (third_confirm.confirm_time - second_confirm.confirm_time).total_seconds() / 60
                        chain.time_to_handle = time_to_handle
                    chain.status = ChainStatus.HANDLED
            except (IndexError, TypeError, ValueError, AttributeError) as e:
                self.warning.add_parsing_error()
                chain.time_to_acknowledge = None

        # 填充确认信息（使用最后一次确认）
        chain.confirmer = last_confirm.confirmer
        chain.confirmer_role = last_confirm.confirmer_role
        chain.confirm_time = last_confirm.confirm_time
        chain.confirm_method = last_confirm.confirm_method
        chain.action_taken = last_confirm.action_taken

        # 计算总时长
        try:
            if last_confirm.confirm_time is not None and report_time is not None:
                chain.total_time = (last_confirm.confirm_time - report_time).total_seconds() / 60
            else:
                chain.total_time = None
        except (TypeError, ValueError, AttributeError):
            chain.total_time = None

        # 判断严重程度
        chain.severity = self._determine_severity(chain)

        # 处理重复确认（保留最后一条的备注）
        if len(confirmations) > 1:
            try:
                chain.notes = f"存在{len(confirmations)}次确认记录，最后确认时间：{last_confirm.confirm_time.strftime('%Y-%m-%d %H:%M')}"
            except (AttributeError, ValueError):
                chain.notes = f"存在{len(confirmations)}次确认记录"

        return chain

    def _determine_severity(
        self,
        chain: ChainLink,
        cv_event=None
    ) -> SeverityLevel:
        """
        判断严重程度

        Args:
            chain: 链路对象
            cv_event: 危急值发出事件（已废弃，保留兼容性）

        Returns:
            严重等级
        """
        # 如果断链，标记为危急
        if chain.confirm_time is None:
            return SeverityLevel.CRITICAL

        # 根据总响应时长判断
        if chain.total_time is None:
            return SeverityLevel.NORMAL

        try:
            if chain.total_time <= 5.0:
                return SeverityLevel.NORMAL
            elif chain.total_time <= 15.0:
                return SeverityLevel.WARNING
            elif chain.total_time <= 30.0:
                return SeverityLevel.SERIOUS
            else:
                return SeverityLevel.CRITICAL
        except (TypeError, ValueError):
            return SeverityLevel.NORMAL

    def detect_broken_chains(self, chains: List[ChainLink]) -> List[ChainLink]:
        """
        检测断链

        Args:
            chains: 链路列表

        Returns:
            断链列表
        """
        return [chain for chain in chains if chain.is_broken()]

    def get_chain_statistics(self, chains: List[ChainLink]) -> Dict:
        """
        获取链路统计信息

        Args:
            chains: 链路列表

        Returns:
            统计信息字典
        """
        total = len(chains)
        broken = len(self.detect_broken_chains(chains))
        confirmed = total - broken

        # 按状态统计
        status_counts = defaultdict(int)
        for chain in chains:
            status_counts[chain.status] += 1

        # 按严重等级统计
        severity_counts = defaultdict(int)
        for chain in chains:
            severity_counts[chain.severity] += 1

        return {
            "total": total,
            "broken": broken,
            "confirmed": confirmed,
            "confirmation_rate": confirmed / total if total > 0 else 0,
            "status_counts": dict(status_counts),
            "severity_counts": dict(severity_counts),
        }


class TimeWindowChainBuilder(ChainBuilder):
    """
    扩展的时间窗口链路构建器
    支持更灵活的时间窗口匹配
    """

    def __init__(
        self,
        base_window_minutes: int = 60,
        allow_multi_window: bool = True,
        max_confirmations_per_cv: int = 5
    ):
        """
        初始化扩展链路构建器

        Args:
            base_window_minutes: 基础时间窗口
            allow_multi_window: 是否允许多时间窗口匹配（向前向后扩展）
            max_confirmations_per_cv: 每个危急值最大确认事件数
        """
        super().__init__(time_window_minutes=base_window_minutes)
        self.allow_multi_window = allow_multi_window
        self.max_confirmations_per_cv = max_confirmations_per_cv

    def _build_confirmation_map(
        self,
        confirmation_events: List[ConfirmationEvent]
    ) -> Dict[Tuple[str, str, datetime], List[ConfirmationEvent]]:
        """
        构建确认事件映射表（支持多时间窗口）
        """
        confirmation_map = defaultdict(list)

        for cf_event in confirmation_events:
            key = (cf_event.patient_id, cf_event.test_item, cf_event.report_time)
            confirmation_map[key].append(cf_event)

        # 排序并限制数量
        for key in confirmation_map:
            confirmation_map[key].sort(key=lambda x: x.confirm_time)
            confirmation_map[key] = confirmation_map[key][:self.max_confirmations_per_cv]

        return confirmation_map

    def _build_single_chain(
        self,
        cv_event: CriticalValueEvent,
        confirmation_map: Dict[Tuple[str, str, datetime], List[ConfirmationEvent]]
    ) -> ChainLink:
        """
        构建单条链路（支持多时间窗口查找）

        Args:
            cv_event: 危急值发出事件
            confirmation_map: 确认事件映射表

        Returns:
            链路对象
        """
        # 构建基础链路对象
        chain = ChainLink(
            patient_id=cv_event.patient_id,
            patient_name=cv_event.patient_name,
            test_item=cv_event.test_item,
            critical_value=cv_event.critical_value,
            dept=cv_event.dept,
            dept_code=cv_event.dept_code,
            report_time=cv_event.report_time,
            lab_operator=cv_event.lab_operator,
            order_no=cv_event.order_no,
            lab_code=cv_event.lab_code,
        )

        unique_confirmations = []

        if self.allow_multi_window:
            # 多时间窗口模式：查找时间上接近的确认事件
            # 基于 (patient_id, test_item) 查找所有确认，然后做模糊时间匹配
            patient_key = (cv_event.patient_id, cv_event.test_item)
            all_confirmations = []

            # 收集所有相关的确认事件
            for (pid, tid, rtime), cfs in confirmation_map.items():
                if pid == cv_event.patient_id and tid == cv_event.test_item:
                    all_confirmations.extend(cfs)

            # 模糊匹配：在时间窗口内且report_time接近的确认
            fuzzy_window = self.time_window_minutes // 4  # 15分钟模糊窗口
            for cf in all_confirmations:
                # report_time 差异在模糊窗口内
                report_time_diff = abs((cf.report_time - cv_event.report_time).total_seconds() / 60)
                if report_time_diff <= fuzzy_window:
                    # confirm_time 在主时间窗口内
                    if self._is_within_time_window(cv_event.report_time, cf.confirm_time):
                        unique_confirmations.append(cf)
        else:
            # 标准模式：精确键匹配
            key = (cv_event.patient_id, cv_event.test_item, cv_event.report_time)
            unique_confirmations = confirmation_map.get(key, [])
            # 过滤出在时间窗口内的确认事件
            unique_confirmations = [
                cf for cf in unique_confirmations
                if self._is_within_time_window(cv_event.report_time, cf.confirm_time)
            ]

        if not unique_confirmations:
            # 断链：无确认事件
            chain = self._infer_broken_chain(chain, cv_event)
        else:
            # 有确认事件，填充确认信息
            chain = self._fill_confirmation(chain, unique_confirmations, cv_event)

        return chain
