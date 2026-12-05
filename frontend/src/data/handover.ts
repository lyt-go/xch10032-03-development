/** 应急演练器材交接看板的接口数据类型。 */

export type OccupancyRow = {
  器材编号: string
  器材名称: string
  当前持有: string
  占用状态: string
  保管凭据: string
  第一次出库号: string
  时段: string
}

export type BatchRow = {
  经费批次: string
  演练环节: string
  领用数量: number
  退还数量: number
  实际使用数量: number
  已结数量: number
  待结数量: number
  已耗支出: number
  待结款: number
  预算台账: number | null
  预算状态: string
}

export type ReceiptRow = {
  id: number
  单据编号: string
  单据类型: string
  器材编号: string
  器材名称: string
  演练环节: string
  经费批次: string
  班次: string
  值班员: string
  出库号: string
  时段: string
  实际使用数量: number
  费用金额: number
  status: string
  可继续办理: boolean
  资格说明: string
}

export type BudgetTodo = {
  预算台账: number
  预算项目: string
  经费批次?: string
  status: string
  已执行?: number
  余额?: number
  待办说明: string
}

export type BoardSnapshot = {
  occupancy: OccupancyRow[]
  batches: BatchRow[]
  receipts: ReceiptRow[]
  budget_todos: BudgetTodo[]
  rules: string[]
}

export type TraceResult = {
  出库号: string
  found: boolean
  第一次领用?: {
    单据编号: string
    器材编号: string
    器材名称: string
    领用数量: number
    班次: string
    值班员: string
    演练环节: string
    经费批次: string
  } | null
  调拨去向?: {
    调拨单: string
    接班班次: string
    接班人: string
    时段: string
    状态: string
    备注: string
  }[]
  chain: ReceiptRow[]
}
