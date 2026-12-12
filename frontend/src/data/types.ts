/** 工作台的记录、分页结果与操作回执。 */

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
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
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
}

/** 沟段区间与冲突明细。 */
export type Segment = [number, number]

export type ConflictOrder = {
  处置联编号: string
  沟编号: string
  起始米: number
  截止米: number
  指派班组: string
  班组名称: string
  状态: string
  来源笔记: number
  相交米数: number
}

export type DisposalOrder = EntryRow & {
  处置联编号: string
  来源笔记: number
  田块编号: string
  沟编号: string
  起始米: number
  截止米: number
  指派班组: string
  班组名称: string
  状态: string
  实测起始米: number | null
  实测截止米: number | null
  完工时间: string | null
  关联耕耘记录: number | null
  事件流水?: Array<Record<string, string>>
}

export type IssueResult = {
  ok: boolean
  message: string
  blocked?: boolean
  entry?: DisposalOrder
  conflicts?: ConflictOrder[]
  free_segments?: Segment[]
}

export type ClaimEntry = {
  ok: boolean
  note: EntryRow
  requested_segment: { 沟编号: string; 起始米: number; 截止米: number }
  blocked: boolean
  conflicts: ConflictOrder[]
  free_segments: Segment[]
  related_orders: DisposalOrder[]
}

export type CrewBoard = {
  ok: boolean
  班组: string
  施工权限: boolean
  权限说明: string
  held_orders: DisposalOrder[]
  other_orders: Array<Pick<DisposalOrder, '处置联编号' | '沟编号' | '起始米' | '截止米' | '状态' | '指派班组'>>
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
