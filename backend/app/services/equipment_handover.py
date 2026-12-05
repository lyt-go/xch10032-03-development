"""应急演练值班交接：器材交接看板领域服务。

承载两班共享器材的签收、调拨、实际使用回执与退还凭据，核心规则：

1. P7 同一时段只在一个演练环节名下算作已领——签收/核验时做时段互斥校验；
2. 器材调拨不合并两个演练的经费批次——调拨单领用数量为 0，批次各自结算；
3. 上午纸单迟到不失效，纸单到达后原签收仍是上午已持有设备的保管凭据；
4. 接班人凭调拨单先取得接班资格，即可开始同一台设备的保管交接；
5. 经费支出只认看板签发并核验通过的实际使用回执，分上午已耗、下午待结登记；
6. 退回的未用物资从应结（待结）数量中剔除；
7. 原值班员可用第一次出库号追溯实际领用和调拨去向。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


# 已取得合法保管/使用效力、会占用设备时段的单据状态
ACTIVE_CUSTODY_STATUS = ("已签收", "可办理", "已结算", "已退还")
# 已经办结、不再占用待办的单据状态
CLOSED_STATUS = ("已结算", "已退还", "已驳回")


def parse_window(value: Any) -> tuple[int, int] | None:
    """把「08:00-10:00」解析为分钟区间，无法解析时返回 None。"""
    try:
        start_text, end_text = str(value).split("-")

        def to_minute(text: str) -> int:
            hour, minute = text.strip().split(":")
            return int(hour) * 60 + int(minute)

        return to_minute(start_text), to_minute(end_text)
    except (ValueError, AttributeError):
        return None


class EquipmentHandoverService(BaseModuleService):
    MODULE = "equipment_handover"
    ENTITY = "交接凭据"
    OPERATION_TERM = "登记凭据"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "单据编号", "单据类型", "器材编号", "器材名称", "演练环节", "经费批次",
        "班次", "值班员", "出库号", "时段", "领用数量", "退还数量",
        "实际使用数量", "费用金额", "保管凭据", "关联单据", "登记日期", "备注说明",
    ]
    REQUIRED_FIELDS = ["单据编号", "单据类型", "器材编号", "器材名称"]
    # 多凭据类型的状态集合而非线性流转；正常终态「已结算」置末，便于工作台统计卡片取数
    STATUS_ORDER = ["待签收", "已签收", "交接中", "待核验", "可办理", "已退还", "已驳回", "已结算"]
    ACTION_RULES = {
        "纸单到达": "已签收",
        "凭调拨单接手": "可办理",
        "核验回执": "可办理",
        "退未用件": "已退还",
        "办理支出": "已结算",
    }
    NEGATIVE_ACTIONS = []

    # 各类凭据登记后的初始状态
    INITIAL_STATUS = {
        "签收单": "待签收",
        "调拨单": "交接中",
        "使用回执": "待核验",
        "退还单": "待核验",
    }

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is None:
            return entry, missing
        initial = self.INITIAL_STATUS.get(entry.get("单据类型", ""))
        if initial:
            entry["status"] = initial
            entry["pending"] = True
        return entry, []

    # ---- 动作流转：全部业务判断留在服务层，路由层不做判断 ----

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """重写外层事务：交接凭据先在本模块落账，支出动作再串行登记经费预算。"""
        with store.edit(self.MODULE):
            entry, message, settlement = self._run_action(entry_id, action)
        if entry is not None and settlement is not None:
            self._register_budget_expense(settlement)
        return entry, message

    def _run_action(
        self, entry_id: int, action: str
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档", None
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围", None

        rows = store.rows(self.MODULE)
        doc_type = entry.get("单据类型", "")

        if action == "纸单到达":
            return self._paper_arrives(entry, rows)
        if action == "凭调拨单接手":
            return self._takeover_by_transfer(entry, rows)
        if action == "核验回执":
            if doc_type == "退还单":
                return self._confirm_return(entry)
            return self._verify_usage_receipt(entry, rows)
        if action == "退未用件":
            return self._confirm_return(entry)
        if action == "办理支出":
            return self._settle_expense(entry, rows)
        return None, f"动作「{action}」当前不可执行", None

    def _paper_arrives(
        self, entry: dict[str, Any], rows: list[dict[str, Any]]
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        if entry.get("单据类型") != "签收单":
            return None, "只有签收单可以办理纸单到达补录", None
        if entry.get("status") != "待签收":
            return None, f"单据当前为「{entry.get('status')}」，无需补录签收", None
        overlap = self._find_overlap(entry, rows)
        if overlap is not None:
            self._reject(entry, f"与{overlap.get('单据编号')}时段互斥：同一台器材同一时段只在一个演练环节名下算作已领")
            return None, f"纸单签收被驳回：{entry.get('器材编号')}同一时段已在{overlap.get('演练环节')}名下领用", None
        entry["status"] = "已签收"
        entry["pending"] = False
        entry["资格说明"] = "原签收纸单已到达，是上午已持有该器材的实际保管凭据，可办理实际使用支出"
        return entry, f"{entry.get('单据编号')}纸单到达，原签收保管凭据生效", None

    def _takeover_by_transfer(
        self, entry: dict[str, Any], rows: list[dict[str, Any]]
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        if entry.get("单据类型") != "调拨单":
            return None, "只有调拨单可以办理接班接手", None
        if entry.get("status") != "交接中":
            return None, f"调拨单当前为「{entry.get('status')}」，不能重复接手", None
        source = next(
            (row for row in rows if row.get("单据编号") == entry.get("关联单据")), None
        )
        if source is None:
            return None, "调拨单缺少关联的原保管凭据，无法核验接班资格", None
        entry["status"] = "可办理"
        entry["pending"] = False
        entry["资格说明"] = "接班人凭调拨单取得接班资格，保管交接成立；调拨不合并两个演练经费批次"
        # 同步给下午环节的实际使用回执打上接班资格
        for row in rows:
            if (
                row.get("单据类型") == "使用回执"
                and row.get("器材编号") == entry.get("器材编号")
                and row.get("status") == "待核验"
            ):
                row["接班资格"] = f"已凭{entry.get('单据编号')}取得接班资格"
                row["资格说明"] = "接班资格已取得，待看板核验实际使用回执"
        return entry, f"接班人凭{entry.get('单据编号')}取得{entry.get('器材编号')}接班资格", None

    def _verify_usage_receipt(
        self, entry: dict[str, Any], rows: list[dict[str, Any]]
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        if entry.get("单据类型") != "使用回执":
            return None, "只有看板签发的实际使用回执可以核验", None
        if entry.get("status") != "待核验":
            return None, f"回执当前为「{entry.get('status')}」，不能重复核验", None
        if not entry.get("接班资格"):
            transfer = next(
                (row for row in rows
                 if row.get("单据类型") == "调拨单"
                 and row.get("器材编号") == entry.get("器材编号")
                 and row.get("status") == "可办理"),
                None,
            )
            if transfer is None:
                return None, "接班人尚未凭调拨单取得接班资格，实际使用回执暂不能核验", None
            entry["接班资格"] = f"已凭{transfer.get('单据编号')}取得接班资格"
        if float(entry.get("实际使用数量") or 0) <= 0:
            self._reject(entry, "回执没有登记实际使用数量，不具备继续办理资格")
            return None, "回执缺少实际使用记录，已驳回", None
        overlap = self._find_overlap(entry, rows)
        if overlap is not None:
            self._reject(
                entry,
                f"与{overlap.get('单据编号')}时段互斥：{entry.get('器材编号')}同一时段只在一个演练环节名下算作已领",
            )
            return None, f"回执核验驳回：与{overlap.get('单据编号')}同时段重复领用同一台器材", None
        entry["status"] = "可办理"
        entry["pending"] = False
        entry["资格说明"] = "实际使用回执已由看板核验通过，具备继续办理支出资格"
        return entry, f"{entry.get('单据编号')}实际使用回执核验通过，可办理支出", None

    def _confirm_return(
        self, entry: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        if entry.get("单据类型") != "退还单":
            return None, "只有退还单可以办理退未用件", None
        if entry.get("status") == "已退还":
            return None, "退还单已办结，不能重复退还", None
        entry["status"] = "已退还"
        entry["pending"] = False
        entry["资格说明"] = "未用物资已退回，退还数量从经费批次应结（待结）数量中剔除"
        return entry, f"{entry.get('单据编号')}未用物资已退回，待结数量已核减", None

    def _settle_expense(
        self, entry: dict[str, Any], rows: list[dict[str, Any]]
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        # 上午原签收纸单到达后（已签收）即实际保管凭据，可直接办理实际使用费用；
        # 看板核验通过的使用回执（可办理）同样具备支出资格。
        if entry.get("status") not in ("可办理", "已签收"):
            return None, f"单据当前为「{entry.get('status')}」，须先核验通过才能办理支出", None
        if entry.get("单据类型") not in ("使用回执", "签收单"):
            return None, f"{entry.get('单据类型')}不办理经费支出", None
        amount = float(entry.get("费用金额") or 0)
        if amount <= 0:
            return None, "单据没有可结算的费用金额，无法办理支出", None
        if float(entry.get("实际使用数量") or 0) <= 0:
            return None, "没有实际使用数量的凭据不能办理支出", None
        label = "上午已耗" if "上午" in str(entry.get("演练环节", "")) else "下午待结款"
        entry["status"] = "已结算"
        entry["pending"] = False
        entry["结算口径"] = label
        entry["资格说明"] = f"经费预算已按看板实际使用回执登记{label}"
        settlement = {
            "批次": entry.get("经费批次"),
            "金额": amount,
            "回执": entry.get("单据编号"),
            "口径": label,
            "环节": entry.get("演练环节"),
        }
        return entry, f"{entry.get('单据编号')}支出已办理，按{label}登记经费预算", settlement

    # ---- 校验辅助 ----

    def _find_overlap(
        self, entry: dict[str, Any], rows: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        """同一台器材、同一时段、不同演练环节的有效领用即互斥（规则 1）。"""
        window = parse_window(entry.get("时段"))
        if window is None:
            return None
        start, end = window
        for row in rows:
            if row is entry or row.get("id") == entry.get("id"):
                continue
            if row.get("器材编号") != entry.get("器材编号"):
                continue
            # 调拨单只转移保管权，不代表任一时段“已领”，不参与互斥
            if row.get("单据类型") == "调拨单":
                continue
            if row.get("status") not in ACTIVE_CUSTODY_STATUS:
                continue
            if row.get("演练环节") == entry.get("演练环节"):
                continue
            other = parse_window(row.get("时段"))
            if other is None:
                continue
            if start < other[1] and other[0] < end:
                return row
        return None

    @staticmethod
    def _reject(entry: dict[str, Any], reason: str) -> None:
        entry["status"] = "已驳回"
        entry["pending"] = False
        entry["abnormal"] = True
        entry["资格说明"] = reason

    # ---- 跨模块经费支出：上午已耗 / 下午待结分别登记，不合并批次 ----

    def _register_budget_expense(self, settlement: dict[str, Any]) -> None:
        batch = settlement["批次"]
        with store.edit("expend_budget"):
            budgets = store.rows("expend_budget")
            budget = next((row for row in budgets if row.get("经费批次") == batch), None)
            if budget is None:
                return
            amount = float(settlement["金额"])
            budget["已执行"] = round(float(budget.get("已执行") or 0) + amount, 2)
            budget["余额"] = round(float(budget.get("预算金额") or 0) - float(budget["已执行"]), 2)
            note = f"{settlement['口径']}：{settlement['回执']} {amount:.2f}元"
            budget["备注说明"] = f"{budget.get('备注说明', '')}；{note}".strip("；")
            if not self._batch_still_open(batch):
                budget["status"] = "已结算"
                budget["pending"] = False

    def _batch_still_open(self, batch: str) -> bool:
        return any(
            row.get("经费批次") == batch and row.get("status") not in CLOSED_STATUS
            for row in store.rows(self.MODULE)
        )

    # ---- 看板聚合 ----

    def board_snapshot(self) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        budgets = store.rows("expend_budget")
        return {
            "occupancy": self._occupancy(rows),
            "batches": self._batch_summaries(rows, budgets),
            "receipts": [self._receipt_view(row) for row in rows],
            "budget_todos": self._budget_todos(rows, budgets),
            "rules": [
                "P7 同一时段只在一个演练环节名下算作已领，时段互斥由系统校验",
                "器材调拨只转移保管权，不合并两个演练的经费批次",
                "上午纸单迟到不失效，纸单到达后原签收仍是实际保管凭据",
                "经费支出只认看板核验通过的实际使用回执，分上午已耗、下午待结登记",
                "退回的未用物资从经费批次应结（待结）数量中剔除",
            ],
        }

    def _occupancy(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for code in sorted({row.get("器材编号") for row in rows if row.get("器材编号")}):
            chain = [row for row in rows if row.get("器材编号") == code]
            name = next((row.get("器材名称") for row in chain if row.get("器材名称")), code)
            transfer = next((row for row in chain if row.get("单据类型") == "调拨单"), None)
            returns = [row for row in chain if row.get("单据类型") == "退还单"]
            pending_return = any(row.get("status") != "已退还" for row in returns)
            latest_usage = next(
                (row for row in reversed(chain) if row.get("单据类型") == "使用回执"), None
            )
            morning = next(
                (row for row in chain if row.get("单据类型") == "签收单" and "上午" in str(row.get("演练环节"))),
                None,
            )
            outbound = next((row.get("出库号") for row in chain if row.get("出库号")), "")
            windows = " / ".join(sorted({str(row.get("时段")) for row in chain if row.get("时段")}))

            if transfer is not None and transfer.get("status") == "交接中":
                state = "交接中（午间换人，凭调拨单办理保管交接）"
                holder = f"{morning.get('班次') if morning else '上午班'} → {transfer.get('班次')}"
                credential = f"调拨单{transfer.get('单据编号')}（原签收{morning.get('单据编号') if morning else ''}纸单迟到）"
            elif transfer is not None and transfer.get("status") == "可办理":
                holder = f"{transfer.get('班次')}·{transfer.get('值班员')}（已接班）"
                if latest_usage is not None and latest_usage.get("status") in ACTIVE_CUSTODY_STATUS:
                    state = "下午环节占用中" + ("（有待退未用件）" if pending_return else "")
                else:
                    state = "下午班已凭调拨单接班，实际使用回执待看板核验"
                credential = f"调拨单{transfer.get('单据编号')}"
                if latest_usage is not None:
                    credential += f"＋回执{latest_usage.get('单据编号')}"
            elif latest_usage is not None:
                holder = f"{latest_usage.get('班次')}·{latest_usage.get('值班员')}"
                if latest_usage.get("status") in ACTIVE_CUSTODY_STATUS:
                    state = "下午环节占用中" + ("（有待退未用件）" if pending_return else "")
                else:
                    state = "下午环节办理中（实际使用回执待核验）"
                credential = str(latest_usage.get("保管凭据") or latest_usage.get("单据编号"))
            else:
                holder = f"{morning.get('班次')}·{morning.get('值班员')}" if morning else "—"
                state = "上午环节占用中"
                credential = str(morning.get("单据编号")) if morning else "—"
            result.append({
                "器材编号": code,
                "器材名称": name,
                "当前持有": holder,
                "占用状态": state,
                "保管凭据": credential,
                "第一次出库号": outbound,
                "时段": windows,
            })
        return result

    def _batch_summaries(
        self, rows: list[dict[str, Any]], budgets: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        batches: list[dict[str, Any]] = []
        for batch in sorted({row.get("经费批次") for row in rows if row.get("经费批次")}):
            chain = [row for row in rows if row.get("经费批次") == batch]
            # 调拨单不产生领用，两个演练批次各自计数，不合并
            issued = sum(float(row.get("领用数量") or 0) for row in chain if row.get("单据类型") != "调拨单")
            returned = sum(float(row.get("退还数量") or 0) for row in chain)
            usage_docs = [
                row for row in chain
                if row.get("单据类型") in ("使用回执", "签收单") and row.get("status") != "已驳回"
            ]
            total_usage = sum(float(row.get("实际使用数量") or 0) for row in usage_docs)
            settled_qty = sum(
                float(row.get("实际使用数量") or 0)
                for row in usage_docs if row.get("status") == "已结算"
            )
            # 待结=已登记实际使用但尚未结算的数量；退还的未用物资不在使用凭据内，自动剔除
            pending_qty = total_usage - settled_qty
            consumed = sum(
                float(row.get("费用金额") or 0)
                for row in chain if row.get("status") == "已结算"
            )
            pending_amount = sum(
                float(row.get("费用金额") or 0)
                for row in chain
                if row.get("单据类型") == "使用回执" and row.get("status") == "可办理"
            )
            budget = next((row for row in budgets if row.get("经费批次") == batch), None)
            batches.append({
                "经费批次": batch,
                "演练环节": next((row.get("演练环节") for row in chain if row.get("演练环节")), ""),
                "领用数量": issued,
                "退还数量": returned,
                "实际使用数量": total_usage,
                "已结数量": settled_qty,
                "待结数量": pending_qty,
                "已耗支出": round(consumed, 2),
                "待结款": round(pending_amount, 2),
                "预算台账": budget.get("id") if budget else None,
                "预算状态": budget.get("status") if budget else "未挂预算",
            })
        return batches

    def _receipt_view(self, row: dict[str, Any]) -> dict[str, Any]:
        eligible, reason = self._eligibility(row)
        return {
            "id": row.get("id"),
            "单据编号": row.get("单据编号"),
            "单据类型": row.get("单据类型"),
            "器材编号": row.get("器材编号"),
            "器材名称": row.get("器材名称"),
            "演练环节": row.get("演练环节"),
            "经费批次": row.get("经费批次"),
            "班次": row.get("班次"),
            "值班员": row.get("值班员"),
            "出库号": row.get("出库号"),
            "时段": row.get("时段"),
            "实际使用数量": row.get("实际使用数量"),
            "费用金额": row.get("费用金额"),
            "status": row.get("status"),
            "可继续办理": eligible,
            "资格说明": row.get("资格说明") or reason,
        }

    def _eligibility(self, row: dict[str, Any]) -> tuple[bool, str]:
        status = row.get("status")
        if status in CLOSED_STATUS:
            return False, f"单据已{status}，无继续办理事项"
        if status == "可办理":
            return True, "看板核验通过，具备继续办理支出资格"
        if status == "已签收":
            if row.get("单据类型") == "签收单" and float(row.get("实际使用数量") or 0) > 0:
                return True, "原签收为实际保管凭据，纸单到达后可办理实际使用费用"
            return False, "保管凭据有效，等待看板签发实际使用回执"
        if status == "待签收":
            return False, "上午纸单迟到，待纸单到达后凭原签收保管凭据办理"
        if status == "交接中":
            return False, "待接班人凭调拨单办理保管交接、取得接班资格"
        if status == "待核验":
            if not row.get("接班资格"):
                return False, "接班资格未取得，须先凭调拨单接手，再核验实际使用"
            return False, "待看板核对实际使用回执后办理"
        return False, "资格待确认"

    def _budget_todos(
        self, rows: list[dict[str, Any]], budgets: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        todos = []
        for budget in budgets:
            batch = budget.get("经费批次")
            if not batch:
                if budget.get("pending"):
                    todos.append({
                        "预算台账": budget.get("id"),
                        "预算项目": budget.get("预算项目"),
                        "status": budget.get("status"),
                        "待办说明": "常规预算待办，与演练器材交接无关",
                    })
                continue
            chain = [row for row in rows if row.get("经费批次") == batch]
            open_receipts = [
                row for row in chain
                if row.get("单据类型") == "使用回执" and row.get("status") not in CLOSED_STATUS
            ]
            pending_return = any(
                row.get("单据类型") == "退还单" and row.get("status") != "已退还" for row in chain
            )
            if not open_receipts and not pending_return and budget.get("status") == "已结算":
                continue
            notes = []
            if open_receipts:
                notes.append(f"实际使用回执待办 {len(open_receipts)} 份")
            if pending_return:
                notes.append("有未用物资待退还，退还后核减待结数量")
            todos.append({
                "预算台账": budget.get("id"),
                "预算项目": budget.get("预算项目"),
                "经费批次": batch,
                "status": budget.get("status"),
                "已执行": budget.get("已执行"),
                "余额": budget.get("余额"),
                "待办说明": "；".join(notes) or "等待看板签发实际使用回执",
            })
        return todos

    def refresh_budget_todos(self) -> dict[str, Any]:
        """刷新预算待办：把看板的待结数量/待结款同步回经费批次预算台账。"""
        rows = store.rows(self.MODULE)
        with store.edit("expend_budget"):
            budgets = store.rows("expend_budget")
            for budget in budgets:
                batch = budget.get("经费批次")
                if not batch:
                    continue
                chain = [row for row in rows if row.get("经费批次") == batch]
                usage_docs = [
                    row for row in chain
                    if row.get("单据类型") in ("使用回执", "签收单") and row.get("status") != "已驳回"
                ]
                pending_qty = sum(
                    float(row.get("实际使用数量") or 0) for row in usage_docs
                    if row.get("status") != "已结算"
                )
                pending_amount = sum(
                    float(row.get("费用金额") or 0) for row in chain
                    if row.get("单据类型") == "使用回执" and row.get("status") == "可办理"
                )
                budget["待结数量"] = pending_qty
                budget["待结款"] = round(pending_amount, 2)
                budget["pending"] = pending_qty > 0 or pending_amount > 0 or budget.get("status") != "已结算"
        return {"ok": True, "budget_todos": self.board_snapshot()["budget_todos"]}

    def trace_by_outbound(self, outbound_no: str) -> dict[str, Any]:
        """原值班员用第一次出库号查实际领用和调拨去向。"""
        chain = [row for row in store.rows(self.MODULE) if row.get("出库号") == outbound_no]
        if not chain:
            return {"出库号": outbound_no, "found": False, "chain": []}
        first_issue = next((row for row in chain if row.get("单据类型") == "签收单"), None)
        transfers = [row for row in chain if row.get("单据类型") == "调拨单"]
        return {
            "出库号": outbound_no,
            "found": True,
            "第一次领用": {
                "单据编号": first_issue.get("单据编号"),
                "器材编号": first_issue.get("器材编号"),
                "器材名称": first_issue.get("器材名称"),
                "领用数量": first_issue.get("领用数量"),
                "班次": first_issue.get("班次"),
                "值班员": first_issue.get("值班员"),
                "演练环节": first_issue.get("演练环节"),
                "经费批次": first_issue.get("经费批次"),
            } if first_issue else None,
            "调拨去向": [
                {
                    "调拨单": row.get("单据编号"),
                    "接班班次": row.get("班次"),
                    "接班人": row.get("值班员"),
                    "时段": row.get("时段"),
                    "状态": row.get("status"),
                    "备注": row.get("备注说明"),
                } for row in transfers
            ],
            "chain": [self._receipt_view(row) for row in chain],
        }
