<template>
  <section class="page" data-module="equipment_handover_board">
    <header class="page-head">
      <div>
        <h2>应急演练器材交接看板</h2>
        <p class="page-desc">
          值班交接专用：两班共享器材占用清单、各经费批次领用/退还/待结实际数量，
          经费预算按看板签发的实际使用回执办理支出。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/equipment_handover">交接凭据台账</RouterLink>
        <button class="btn primary" data-testid="refresh-budget" type="button" :disabled="busy" @click="refreshTodos">
          {{ busy ? '刷新中…' : '刷新预算待办' }}
        </button>
      </div>
    </header>

    <p v-if="message" class="board-message" :class="{ error: hasError }" role="status">{{ message }}</p>

    <!-- 规则提示 -->
    <section class="rule-box">
      <h3 class="section-title">交接规则</h3>
      <ul class="rule-list">
        <li v-for="rule in snapshot?.rules ?? []" :key="rule">{{ rule }}</li>
      </ul>
    </section>

    <!-- 统计卡片 -->
    <div class="stat-row">
      <article class="stat-card" v-for="card in summaryCards" :key="card.label">
        <span class="stat-label">{{ card.label }}</span>
        <strong class="stat-value">{{ card.value }}</strong>
      </article>
    </div>

    <!-- 一、两班共享器材占用清单 -->
    <h3 class="section-title">一、两班共享器材占用清单</h3>
    <div class="table-scroll">
      <table class="data-table" data-testid="occupancy-table">
        <thead>
          <tr>
            <th>器材编号</th><th>器材名称</th><th>当前持有</th><th>占用状态</th>
            <th>保管凭据</th><th>第一次出库号</th><th>占用时段</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in snapshot?.occupancy ?? []" :key="row.器材编号" :data-testid="`occ-${row.器材编号}`">
            <td><strong>{{ row.器材编号 }}</strong></td>
            <td>{{ row.器材名称 }}</td>
            <td>{{ row.当前持有 }}</td>
            <td><span :class="['badge', occupancyClass(row.占用状态)]">{{ row.占用状态 }}</span></td>
            <td>{{ row.保管凭据 }}</td>
            <td>
              <button class="link" type="button" @click="trace(row.第一次出库号)">{{ row.第一次出库号 }}</button>
            </td>
            <td>{{ row.时段 }}</td>
          </tr>
          <tr v-if="!(snapshot?.occupancy.length)">
            <td colspan="7" class="empty-state">暂无共享器材占用记录</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 二、经费批次领用/退还/待结实际数量 -->
    <h3 class="section-title">二、各经费批次实际数量（调拨不合并两个演练批次）</h3>
    <div class="table-scroll">
      <table class="data-table" data-testid="batch-table">
        <thead>
          <tr>
            <th>经费批次</th><th>演练环节</th><th>领用数量</th><th>退还数量</th>
            <th>实际使用数量</th><th>已结数量</th><th>待结数量</th><th>已耗支出(元)</th><th>待结款(元)</th><th>预算状态</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="batch in snapshot?.batches ?? []" :key="batch.经费批次" :data-testid="`batch-${batch.经费批次}`">
            <td><strong>{{ batch.经费批次 }}</strong></td>
            <td>{{ batch.演练环节 }}</td>
            <td>{{ batch.领用数量 }}</td>
            <td>{{ batch.退还数量 }}</td>
            <td>{{ batch.实际使用数量 }}</td>
            <td>{{ batch.已结数量 }}</td>
            <td><strong :class="{ 'text-warn': batch.待结数量 > 0 }">{{ batch.待结数量 }}</strong></td>
            <td>{{ batch.已耗支出.toFixed(2) }}</td>
            <td><strong :class="{ 'text-warn': batch.待结款 > 0 }">{{ batch.待结款.toFixed(2) }}</strong></td>
            <td><span class="badge info">{{ batch.预算状态 }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="hint">退回的未用物资只计入「退还数量」，从应结（待结）数量中剔除，不产生费用。</p>

    <!-- 三、回执继续办理资格 -->
    <h3 class="section-title">三、签收回执与继续办理资格核对</h3>
    <form class="filter-bar" @submit.prevent="trace(traceNo)">
      <label class="filter-item">
        <span>第一次出库号追溯</span>
        <input v-model="traceNo" data-testid="trace-input" placeholder="如 CK-0615-01" />
      </label>
      <button class="btn" data-testid="trace-btn" type="submit">查实际领用与调拨去向</button>
    </form>
    <div v-if="traceResult" class="trace-box" data-testid="trace-result">
      <template v-if="traceResult.found">
        <p>
          第一次领用：<strong>{{ traceResult.第一次领用?.单据编号 }}</strong>
          （{{ traceResult.第一次领用?.器材编号 }} {{ traceResult.第一次领用?.器材名称 }}，
          领用 {{ traceResult.第一次领用?.领用数量 }}，{{ traceResult.第一次领用?.班次 }}·{{ traceResult.第一次领用?.值班员 }}，
          批次 {{ traceResult.第一次领用?.经费批次 }}）
        </p>
        <p>调拨去向：</p>
        <ul>
          <li v-for="t in traceResult.调拨去向" :key="t.调拨单">
            {{ t.调拨单 }} → {{ t.接班班次 }}·{{ t.接班人 }}（{{ t.时段 }}，{{ t.状态 }}）：{{ t.备注 }}
          </li>
          <li v-if="!traceResult.调拨去向?.length">该出库号暂无调拨记录</li>
        </ul>
      </template>
      <p v-else class="error-text">出库号 {{ traceResult.出库号 }} 未查到交接记录</p>
    </div>

    <div class="table-scroll">
      <table class="data-table" data-testid="receipt-table">
        <thead>
          <tr>
            <th>单据编号</th><th>类型</th><th>器材</th><th>演练环节</th><th>经费批次</th>
            <th>班次/值班员</th><th>时段</th><th>实际使用</th><th>费用(元)</th><th>状态</th><th>继续办理资格</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="receipt in snapshot?.receipts ?? []" :key="receipt.单据编号"
              :data-testid="`receipt-${receipt.id}`" :data-status="receipt.status">
            <td><strong>{{ receipt.单据编号 }}</strong></td>
            <td>{{ receipt.单据类型 }}</td>
            <td>{{ receipt.器材编号 }} {{ receipt.器材名称 }}</td>
            <td>{{ receipt.演练环节 }}</td>
            <td>{{ receipt.经费批次 }}</td>
            <td>{{ receipt.班次 }}·{{ receipt.值班员 }}</td>
            <td>{{ receipt.时段 }}</td>
            <td>{{ receipt.实际使用数量 }}</td>
            <td>{{ Number(receipt.费用金额).toFixed(2) }}</td>
            <td><span :class="['badge', statusClass(receipt.status)]">{{ receipt.status }}</span></td>
            <td>
              <span :class="['mini-badge', receipt.可继续办理 ? 'ok' : 'warn']">
                {{ receipt.可继续办理 ? '有资格' : '无资格' }}
              </span>
              <span class="cell-note">{{ receipt.资格说明 }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 四、预算待办 -->
    <h3 class="section-title">四、经费预算待办（按看板回执分别登记上午已耗与下午待结款）</h3>
    <div class="table-scroll">
      <table class="data-table" data-testid="budget-todo-table">
        <thead>
          <tr><th>台账#</th><th>预算项目</th><th>经费批次</th><th>状态</th><th>已执行</th><th>余额</th><th>待办说明</th></tr>
        </thead>
        <tbody>
          <tr v-for="todo in snapshot?.budget_todos ?? []" :key="todo.预算台账">
            <td>{{ todo.预算台账 }}</td>
            <td>{{ todo.预算项目 }}</td>
            <td>{{ todo.经费批次 ?? '—' }}</td>
            <td><span class="badge info">{{ todo.status }}</span></td>
            <td>{{ todo.已执行 ?? '—' }}</td>
            <td>{{ todo.余额 ?? '—' }}</td>
            <td>{{ todo.待办说明 }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { request } from '@/api/client'
import type { BoardSnapshot, TraceResult } from '@/data/handover'

const snapshot = ref<BoardSnapshot | null>(null)
const message = ref('')
const hasError = ref(false)
const busy = ref(false)
const traceNo = ref('CK-0615-01')
const traceResult = ref<TraceResult | null>(null)

const summaryCards = computed(() => {
  const data = snapshot.value
  if (!data) return []
  const occupied = data.occupancy.filter((row) => row.占用状态.includes('占用')).length
  const pendingReceipts = data.receipts.filter((row) => !['已结算', '已退还', '已驳回'].includes(row.status)).length
  const pendingAmount = data.batches.reduce((sum, batch) => sum + batch.待结款, 0)
  return [
    { label: '共享器材数', value: data.occupancy.length },
    { label: '占用中器材', value: occupied },
    { label: '待办凭据', value: pendingReceipts },
    { label: '待结款合计(元)', value: pendingAmount.toFixed(2) },
  ]
})

function occupancyClass(state: string): string {
  if (state.includes('交接中')) return 'warn'
  if (state.includes('待核验') || state.includes('待看板')) return 'info'
  return 'ok'
}

function statusClass(status: string): string {
  if (status === '已驳回') return 'danger'
  if (status === '已结算' || status === '已退还' || status === '已签收') return 'ok'
  if (status === '可办理') return 'info'
  return 'warn'
}

async function loadBoard() {
  message.value = ''
  hasError.value = false
  try {
    const response = await request('/api/handover/board')
    if (!response.ok) throw new Error(`接口返回 ${response.status}`)
    snapshot.value = await response.json()
  } catch (error) {
    hasError.value = true
    message.value = error instanceof Error ? error.message : '看板数据读取失败'
  }
}

async function refreshTodos() {
  busy.value = true
  message.value = ''
  hasError.value = false
  try {
    const response = await request('/api/handover/refresh-budget-todos', { method: 'POST' })
    const payload = await response.json()
    if (!response.ok || !payload.ok) throw new Error('预算待办刷新失败')
    message.value = '预算待办已按看板实际使用回执刷新，待结数量与待结款已写回经费批次台账'
    await loadBoard()
  } catch (error) {
    hasError.value = true
    message.value = error instanceof Error ? error.message : '预算待办刷新失败'
  } finally {
    busy.value = false
  }
}

async function trace(outbound: string) {
  const no = outbound.trim()
  if (!no) return
  message.value = ''
  hasError.value = false
  try {
    const response = await request(`/api/handover/trace?${new URLSearchParams({ 出库号: no })}`)
    if (!response.ok) throw new Error(`接口返回 ${response.status}`)
    traceResult.value = await response.json()
  } catch (error) {
    hasError.value = true
    message.value = error instanceof Error ? error.message : '出库号追溯失败'
  }
}

onMounted(loadBoard)
</script>

<style scoped>
.page-desc { color: #666; font-size: 14px; }
.rule-box { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px 16px; margin: 12px 0; }
.rule-list { margin: 8px 0 0; padding-left: 20px; color: #555; font-size: 13px; line-height: 1.9; }
.section-title { margin: 24px 0 12px; font-size: 17px; color: #333; }
.stat-row { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; margin: 16px 0; }
.stat-card { background: white; border: 1px solid #e5e5e5; border-radius: 8px; padding: 16px; text-align: center; }
.stat-label { display: block; font-size: 13px; color: #999; margin-bottom: 6px; }
.stat-value { font-size: 26px; font-weight: 700; color: #222; }
.table-scroll { overflow-x: auto; }
.data-table { width: 100%; border-collapse: collapse; font-size: 13px; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
.data-table th { background: #f5f7fa; text-align: left; padding: 10px 12px; font-weight: 600; color: #444; border-bottom: 2px solid #e8eaed; white-space: nowrap; }
.data-table td { padding: 9px 12px; border-bottom: 1px solid #f0f0f0; vertical-align: top; }
.data-table tbody tr:hover { background: #fafbfc; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 500; white-space: nowrap; }
.badge.ok { background: #e6f4ea; color: #137333; }
.badge.danger { background: #fce8e6; color: #c5221f; }
.badge.warn { background: #fef7e0; color: #b06000; }
.badge.info { background: #e8f0fe; color: #1967d2; }
.mini-badge { display: inline-block; padding: 1px 6px; border-radius: 3px; font-size: 11px; white-space: nowrap; }
.mini-badge.ok { background: #e6f4ea; color: #137333; }
.mini-badge.warn { background: #fef7e0; color: #b06000; }
.cell-note { display: block; color: #777; font-size: 12px; margin-top: 2px; max-width: 260px; }
.text-warn { color: #b06000; }
.error-text { color: #c5221f; }
.hint { color: #888; font-size: 12px; margin: 8px 2px; }
.board-message { padding: 10px 14px; border-radius: 6px; background: #e6f4ea; color: #137333; font-size: 13px; }
.board-message.error { background: #fce8e6; color: #c5221f; }
.trace-box { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px 16px; margin: 12px 0; font-size: 13px; }
.trace-box ul { margin: 6px 0; padding-left: 20px; }
.btn { padding: 6px 16px; border: 1px solid #d0d0d0; border-radius: 4px; background: white; cursor: pointer; font-size: 13px; text-decoration: none; display: inline-block; }
.btn:hover { background: #f5f5f5; }
.btn.primary { background: #1a73e8; color: white; border-color: #1a73e8; }
.btn:disabled { opacity: .6; cursor: not-allowed; }
.link { color: #1a73e8; background: none; border: none; padding: 0; cursor: pointer; font-size: 13px; }
.filter-bar { display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap; margin: 12px 0; }
.filter-item { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: #555; }
.filter-item input { padding: 6px 10px; border: 1px solid #d0d0d0; border-radius: 4px; min-width: 220px; }
.empty-state { text-align: center; color: #999; padding: 24px; }
</style>
