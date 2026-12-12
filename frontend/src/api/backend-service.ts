import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  ClaimEntry,
  CrewBoard,
  EntryRow,
  IssueResult,
  OverviewResult,
  PageResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

/** 跨模块业务 API */
export async function fetchBusinessApi(endpoint: string): Promise<Record<string, unknown>> {
  const response = await request(`/api/business/${endpoint}`)
  if (!response.ok) throw new Error('跨模块数据加载失败')
  return response.json()
}

/** 跨模块路由映射：当前页面关联哪些跨模块接口 */
export const CROSS_MODULE_MAP: Record<string, Array<{ label: string; endpoint: string }>> = {
  field: [
    { label: '土壤检测匹配', endpoint: 'field-soil' },
    { label: '灌溉水源匹配', endpoint: 'field-water' },
  ],
  seed: [
    { label: '种植计划关联', endpoint: 'seed-seaplan' },
  ],
  fertilize: [
    { label: '肥力质检建议', endpoint: 'fertilize-quality' },
  ],
  pesticide: [
    { label: '药残检测建议', endpoint: 'pesticide-quality' },
  ],
  harvest: [
    { label: '仓储入库建议', endpoint: 'harvest-storage' },
  ],
  drying: [
    { label: '水分质检建议', endpoint: 'drying-quality' },
  ],
  task: [
    { label: '农机调配匹配', endpoint: 'task-machine' },
  ],
  change: [
    { label: '计划阻塞检查', endpoint: 'change-hold-plan' },
  ],
  progress: [
    { label: '全模块看板', endpoint: 'progress-dashboard' },
  ],
  handover: [
    { label: '未完成项冻结', endpoint: 'handover-freeze' },
    { label: '计划阻塞检查', endpoint: 'change-hold-plan' },
  ],
  seasonplan: [
    { label: '计划阻塞检查', endpoint: 'change-hold-plan' },
    { label: '全模块看板', endpoint: 'progress-dashboard' },
  ],
}

// ---- 耕耘处置联链路 ----

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return (await response.json()) as T
}

/** 农技员从笔记标注的沟段签出处置联。 */
export function issueDisposalOrder(payload: {
  来源笔记: number
  沟编号: string
  起始米: number
  截止米: number
  指派班组: string
  田块编号?: string
  备注说明?: string
}): Promise<IssueResult> {
  return postJson('/api/disposal/issue', payload)
}

/** 受领入口：回到某笔笔记，查看被哪些未完结联阻塞、无争议分段是哪些。 */
export async function fetchClaimEntry(noteId: number): Promise<ClaimEntry> {
  const response = await request(`/api/disposal/claim-entry/${noteId}`)
  if (!response.ok) throw new Error('受领入口读取失败')
  return (await response.json()) as ClaimEntry
}

/** 持联班组受领现场任务。 */
export function acceptDisposalOrder(
  orderId: number,
  班组编号: string,
): Promise<ActionResult & { entry?: EntryRow }> {
  return postJson(`/api/disposal/${orderId}/accept`, { 班组编号 })
}

/** 持联班组报完工实测，回填耕耘记录；重复提交由后端幂等处理。 */
export function completeDisposalOrder(
  orderId: number,
  payload: {
    班组编号: string
    实测起始米: number
    实测截止米: number
    完工证据: string
    幂等键?: string
  },
): Promise<ActionResult & { duplicate?: boolean; tillage_id?: number; entry?: EntryRow }> {
  return postJson(`/api/disposal/${orderId}/complete`, payload)
}

/** 耕耘台：班组只实办自己持有的联，其余联只读查看进度。 */
export function fetchCrewBoard(班组编号: string): Promise<CrewBoard> {
  return postJson('/api/disposal/crew-board', { 班组编号 })
}

/** 同田同沟重合观察归并视图。 */
export async function fetchMergedObservations(
  田块编号?: string,
): Promise<{
  groups: Array<{
    田块编号: string
    沟编号: string
    观察笔数: number
    笔记: EntryRow[]
    归并区间: [number, number][]
  }>
}> {
  const query = 田块编号 ? `?${new URLSearchParams({ 田块编号 })}` : ''
  const response = await request(`/api/disposal/merged-observations${query}`)
  if (!response.ok) throw new Error('重合观察归并读取失败')
  return await response.json()
}
