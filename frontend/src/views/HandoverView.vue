<template>
  <section class="page handover-page" data-testid="handover-page">
    <header class="page-head">
      <div>
        <h2>排班交接核验</h2>
        <p class="page-desc">
          交接入口必须关联排班核验回执：回执按证书实际覆盖区间与岗位逐段核验，
          没有有效证据覆盖的时段不能正式交接；证书撤销后未办班段即时失效，已办班段凭原凭据复查。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-issue-receipt" type="button" @click="showIssue = true">
          签发核验回执
        </button>
        <button class="btn" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>排班单编号</span>
        <input v-model="shiftFilter" data-testid="filter-shift" placeholder="按排班单编号过滤" />
      </label>
      <label class="filter-item">
        <span>船员姓名</span>
        <input v-model="crewFilter" data-testid="filter-crew" placeholder="按船员姓名过滤" />
      </label>
      <button class="btn" data-testid="query-receipt" type="submit">查询回执</button>
      <button class="btn ghost" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div v-for="receipt in receipts" :key="receipt.id" class="receipt-card" :data-testid="`receipt-${receipt.id}`">
      <header class="receipt-head">
        <div>
          <strong>回执 #{{ receipt.id }}</strong>
          <span class="receipt-meta">排班单 {{ receipt.shift_id }} · {{ receipt.crew_name }} · {{ receipt.position }}</span>
          <span class="receipt-meta">窗口 {{ receipt.window_start }} 至 {{ receipt.window_end }}</span>
        </div>
        <span class="badge" :class="receipt.fully_covered ? 'badge-ok' : 'badge-gap'">
          {{ receipt.fully_covered ? '全覆盖' : '存在缺口' }}
        </span>
      </header>

      <dl class="receipt-summary">
        <dt>实际覆盖区间</dt>
        <dd>{{ formatRanges(receipt.covered_ranges) || '—' }}</dd>
        <dt>未覆盖缺口</dt>
        <dd :class="{ 'gap-text': receipt.gaps.length }">{{ formatRanges(receipt.gaps) || '无' }}</dd>
        <dt>证据证书</dt>
        <dd>
          <span v-for="item in receipt.evidence" :key="item.cert_id" class="evidence-chip">
            {{ item.证书编号 }}（{{ item.有效期至 }} 止）
          </span>
          <span v-if="!receipt.evidence.length" class="gap-text">无有效证据</span>
        </dd>
      </dl>

      <table class="data-table segment-table">
        <thead>
          <tr>
            <th>班段</th>
            <th>时段</th>
            <th>证书覆盖</th>
            <th>缺口</th>
            <th>下午最早接续</th>
            <th>交接状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="segment in receipt.segments" :key="segment.code" :data-testid="`segment-${receipt.id}-${segment.code}`">
            <td>{{ segment.label }}</td>
            <td>{{ segment.start }} 至 {{ segment.end }}</td>
            <td>
              <span :class="segment.covered ? 'badge badge-ok' : 'badge badge-gap'">
                {{ segment.covered ? '已覆盖' : '未覆盖' }}
              </span>
            </td>
            <td :class="{ 'gap-text': segment.gaps.length }">{{ formatRanges(segment.gaps) || '—' }}</td>
            <td>{{ segment.code === 'PM' ? segment.next_cover_start || '暂无可接续时刻' : '—' }}</td>
            <td>{{ handoverStatus(receipt.id, segment.code) }}</td>
            <td class="row-actions">
              <button
                class="link"
                type="button"
                :disabled="!segment.covered || isHanded(receipt.id, segment.code)"
                :data-testid="`handover-${receipt.id}-${segment.code}`"
                @click="openHandover(receipt, segment)"
              >
                {{ isHanded(receipt.id, segment.code) ? '已交接' : '办理交接' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <p v-if="!receipts.length" class="empty-state">暂无核验回执，可先为排班单签发回执。</p>

    <section class="handover-records" data-testid="handover-records">
      <h3>已交接班段（原凭据复查）</h3>
      <table class="data-table">
        <thead>
          <tr>
            <th>交接编号</th>
            <th>回执</th>
            <th>排班单</th>
            <th>班段</th>
            <th>时段</th>
            <th>船员/岗位</th>
            <th>接手人</th>
            <th>交接时刻</th>
            <th>证据快照</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in handovers" :key="item.id" :data-testid="`handover-row-${item.id}`">
            <td>#{{ item.id }}</td>
            <td>#{{ item.receipt_id }}</td>
            <td>{{ item.shift_id }}</td>
            <td>{{ item.segment_label }}</td>
            <td>{{ item.start }} 至 {{ item.end }}</td>
            <td>{{ item.crew_name }} / {{ item.position }}</td>
            <td>{{ item.receiver || '本人值班' }}</td>
            <td>{{ item.handed_at }}</td>
            <td>
              <span v-for="snap in item.evidence_snapshot" :key="snap.cert_id" class="evidence-chip">
                {{ snap.证书编号 }}
              </span>
            </td>
          </tr>
          <tr v-if="!handovers.length">
            <td colspan="9" class="empty-state">暂无已交接班段</td>
          </tr>
        </tbody>
      </table>
    </section>

    <div v-if="showIssue" class="modal-backdrop" data-testid="issue-modal">
      <form class="modal" @submit.prevent="submitIssue">
        <h3>签发排班核验回执</h3>
        <label class="create-field">
          <span>排班单编号</span>
          <input v-model.number="issueShiftId" data-testid="issue-shift-id" type="number" required />
        </label>
        <p class="page-desc">回执会按当前证书状态实时计算覆盖区间与缺口，存在缺口也可签发，供船长先办已覆盖班段。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showIssue = false">取消</button>
          <button class="btn primary" data-testid="submit-issue" type="submit" :disabled="issuing">
            {{ issuing ? '提交中…' : '确认签发' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="handoverForm" class="modal-backdrop" data-testid="handover-modal">
      <form class="modal" @submit.prevent="submitHandover">
        <h3>办理{{ handoverForm.segment.label }}交接</h3>
        <p class="page-desc">
          关联回执 #{{ handoverForm.receipt.id }}，班段 {{ handoverForm.segment.start }} 至
          {{ handoverForm.segment.end }}；交接瞬间会重新校验证书是否仍有效。
        </p>
        <label v-if="handoverForm.segment.code === 'FULL'" class="create-field">
          <span>接手人（整班交接须核验其本人证书覆盖）</span>
          <input v-model="handoverForm.receiver" data-testid="handover-receiver" required />
        </label>
        <label class="create-field">
          <span>备注</span>
          <input v-model="handoverForm.remark" data-testid="handover-remark" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="handoverForm = null">取消</button>
          <button class="btn primary" data-testid="submit-handover" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认交接' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ receipts.length }} 张回执 · {{ handovers.length }} 笔已交接班段</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  createShiftHandover,
  issueShiftReceipt,
  listShiftHandovers,
  listShiftReceipts,
} from '@/api/handover-service'
import type { CoverageRange, ReceiptSegment, ShiftHandover, ShiftReceipt } from '@/data/types'

const receipts = ref<ShiftReceipt[]>([])
const handovers = ref<ShiftHandover[]>([])
const shiftFilter = ref('')
const crewFilter = ref('')
const errorMessage = ref('')
const showIssue = ref(false)
const issueShiftId = ref<number | null>(null)
const issuing = ref(false)
const submitting = ref(false)
const handoverForm = ref<{
  receipt: ShiftReceipt
  segment: ReceiptSegment
  receiver: string
  remark: string
} | null>(null)

function formatRanges(ranges: CoverageRange[]): string {
  return ranges.map((item) => `${item.start} 至 ${item.end}`).join('；')
}

function handoverStatus(receiptId: number, segmentCode: string): string {
  const found = handovers.value.find(
    (item) => item.receipt_id === receiptId && item.segment_code === segmentCode,
  )
  return found ? `已交接（#${found.id}）` : '待交接'
}

function isHanded(receiptId: number, segmentCode: string): boolean {
  return handovers.value.some(
    (item) => item.receipt_id === receiptId && item.segment_code === segmentCode,
  )
}

function resetFilters() {
  shiftFilter.value = ''
  crewFilter.value = ''
  void reload()
}

async function reload() {
  errorMessage.value = ''
  try {
    const [receiptPayload, handoverPayload] = await Promise.all([
      listShiftReceipts({
        shiftId: shiftFilter.value ? Number(shiftFilter.value) : undefined,
        crewName: crewFilter.value || undefined,
      }),
      listShiftHandovers(
        shiftFilter.value ? { shiftId: Number(shiftFilter.value) } : {},
      ),
    ])
    receipts.value = receiptPayload.items
    handovers.value = handoverPayload.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交接数据读取失败'
  }
}

async function submitIssue() {
  if (issueShiftId.value === null) return
  issuing.value = true
  errorMessage.value = ''
  try {
    const result = await issueShiftReceipt(issueShiftId.value)
    if (!result.ok) throw new Error(result.message)
    showIssue.value = false
    issueShiftId.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '回执签发失败'
  } finally {
    issuing.value = false
  }
}

function openHandover(receipt: ShiftReceipt, segment: ReceiptSegment) {
  handoverForm.value = { receipt, segment, receiver: '', remark: '' }
}

async function submitHandover() {
  if (!handoverForm.value) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await createShiftHandover({
      receiptId: handoverForm.value.receipt.id,
      segmentLabel: handoverForm.value.segment.label,
      receiver: handoverForm.value.receiver,
      remark: handoverForm.value.remark,
    })
    if (!result.ok) throw new Error(result.message)
    handoverForm.value = null
    // 交接后回执覆盖可能变化（如证书刚被撤销），重新拉取并按现状重算
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '交接失败'
  } finally {
    submitting.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.receipt-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.receipt-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}
.receipt-meta {
  color: var(--muted);
  font-size: 12px;
  margin-left: 10px;
}
.badge {
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
}
.badge-ok {
  background: #dcfae6;
  color: #15803d;
}
.badge-gap {
  background: #fee4e2;
  color: #b42318;
}
.receipt-summary {
  display: grid;
  grid-template-columns: 110px 1fr;
  gap: 6px 12px;
  margin: 0 0 12px;
  font-size: 13px;
}
.receipt-summary dt {
  color: var(--muted);
}
.receipt-summary dd {
  margin: 0;
}
.gap-text {
  color: #b42318;
}
.evidence-chip {
  display: inline-block;
  background: #eef2ff;
  border: 1px solid #c7d2fe;
  border-radius: 6px;
  padding: 1px 8px;
  margin-right: 6px;
  font-size: 12px;
}
.segment-table {
  margin-bottom: 4px;
}
.handover-records {
  margin-top: 18px;
}
.handover-records h3 {
  font-size: 15px;
}
.link:disabled {
  color: #94a3b8;
  cursor: not-allowed;
}
</style>
