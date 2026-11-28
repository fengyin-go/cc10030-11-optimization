/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: EntryRow | Record<string, unknown> | null
}

export type CoverageRange = {
  start: string
  end: string
}

export type ReceiptSegment = {
  code: string
  label: string
  start: string
  end: string
  covered: boolean
  covered_ranges: CoverageRange[]
  gaps: CoverageRange[]
  evidence_cert_ids: number[]
  next_cover_start: string
}

export type ReceiptEvidence = {
  cert_id: number
  证书编号: string
  证书类型: string
  适用岗位: string
  签发日期: string
  有效期至: string
  still_valid?: boolean
}

export type ShiftReceipt = {
  id: number
  shift_id: number
  crew_name: string
  position: string
  window_start: string
  window_end: string
  covered_ranges: CoverageRange[]
  gaps: CoverageRange[]
  evidence: ReceiptEvidence[]
  fully_covered: boolean
  segments: ReceiptSegment[]
  status: string
  created_at: string
}

export type ShiftHandover = {
  id: number
  receipt_id: number
  shift_id: number
  segment_code: string
  segment_label: string
  start: string
  end: string
  crew_name: string
  position: string
  receiver: string
  status: string
  handed_at: string
  evidence_snapshot: ReceiptEvidence[]
  remark: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
