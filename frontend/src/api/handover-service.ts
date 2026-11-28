import { request } from './client'
import type { ActionResult, ShiftHandover, ShiftReceipt } from '@/data/types'

/** 为排班单签发（或补签）核验回执，回执按当前证书状态如实给出覆盖区间与缺口。 */
export async function issueShiftReceipt(shiftId: number): Promise<ActionResult> {
  const response = await request('/api/crew-shift/receipts', {
    method: 'POST',
    body: JSON.stringify({ shift_id: shiftId }),
  })
  return await response.json()
}

/** 列出排班核验回执，可按排班单或船员过滤；覆盖情况按证书现状实时重算。 */
export async function listShiftReceipts(params: {
  shiftId?: number
  crewName?: string
} = {}): Promise<{ items: ShiftReceipt[]; total: number }> {
  const query = new URLSearchParams()
  if (params.shiftId !== undefined) query.set('shift_id', String(params.shiftId))
  if (params.crewName) query.set('crew_name', params.crewName)
  const response = await request(`/api/crew-shift/receipts?${query.toString()}`)
  if (!response.ok) throw new Error('排班核验回执读取失败')
  return await response.json()
}

/** 回执详情：含各班段覆盖情况与已办理的交接记录。 */
export async function getShiftReceipt(
  receiptId: number,
): Promise<{ ok: boolean; message?: string; receipt?: ShiftReceipt; handovers?: ShiftHandover[] }> {
  const response = await request(`/api/crew-shift/receipts/${receiptId}`)
  if (!response.ok) throw new Error('排班核验回执读取失败')
  return await response.json()
}

/** 交接入口：必须关联回执并指定班段（上午/下午/整班），整班须核对接手人。 */
export async function createShiftHandover(payload: {
  receiptId: number
  segmentLabel: string
  receiver?: string
  remark?: string
}): Promise<ActionResult> {
  const response = await request('/api/crew-shift/handovers', {
    method: 'POST',
    body: JSON.stringify({
      receipt_id: payload.receiptId,
      segment_label: payload.segmentLabel,
      receiver: payload.receiver ?? '',
      remark: payload.remark ?? '',
    }),
  })
  return await response.json()
}

/** 已交接的有效班段清单，可对原凭据（证据快照）复查。 */
export async function listShiftHandovers(params: {
  shiftId?: number
  receiptId?: number
} = {}): Promise<{ items: ShiftHandover[]; total: number }> {
  const query = new URLSearchParams()
  if (params.shiftId !== undefined) query.set('shift_id', String(params.shiftId))
  if (params.receiptId !== undefined) query.set('receipt_id', String(params.receiptId))
  const response = await request(`/api/crew-shift/handovers?${query.toString()}`)
  if (!response.ok) throw new Error('交接班段读取失败')
  return await response.json()
}
