<template>
  <section class="page" data-module="disposal">
    <header class="page-head">
      <div>
        <h2>耕耘处置联</h2>
        <p class="page-desc">
          从农事笔记标注的沟段签出处置联，按现场丈量分派给具施工权限的班组；
          同沟段重合不能同时派两队，完工实测回填耕耘记录，历史只追加不删除。
        </p>
      </div>
    </header>

    <div class="tab-row">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        class="btn"
        :class="{ primary: activeTab === tab.key }"
        type="button"
        @click="activeTab = tab.key"
      >
        {{ tab.label }}
      </button>
    </div>

    <p v-if="message" class="page-foot" :class="{ 'error-text': !messageOk }" data-testid="disposal-message">
      {{ message }}
    </p>

    <!-- 1. 签出处置联 -->
    <div v-if="activeTab === 'issue'" class="panel">
      <h3>处置受领入口 · 签出处置联</h3>
      <form class="filter-bar" @submit.prevent="submitIssue">
        <label class="filter-item">
          <span>来源笔记 id</span>
          <input v-model.number="issueForm.来源笔记" data-testid="issue-note" type="number" required />
        </label>
        <label class="filter-item">
          <span>沟编号</span>
          <input v-model="issueForm.沟编号" data-testid="issue-ditch" required />
        </label>
        <label class="filter-item">
          <span>起始米</span>
          <input v-model.number="issueForm.起始米" data-testid="issue-start" type="number" step="0.1" required />
        </label>
        <label class="filter-item">
          <span>截止米</span>
          <input v-model.number="issueForm.截止米" data-testid="issue-end" type="number" step="0.1" required />
        </label>
        <label class="filter-item">
          <span>指派班组编号</span>
          <input v-model="issueForm.指派班组" data-testid="issue-crew" required list="crew-list" />
          <datalist id="crew-list">
            <option v-for="crew in crews" :key="String(crew.id)" :value="String(crew.班组编号)">
              {{ crew.班组名称 }}（{{ crew.耕耘施工权限 === '是' ? '有权限' : '无权限' }}）
            </option>
          </datalist>
        </label>
        <button class="btn primary" data-testid="issue-submit" type="submit">签出处置联</button>
      </form>

      <div v-if="lastIssue && !lastIssue.ok && lastIssue.blocked" class="block-box" data-testid="issue-blocked">
        <h4>同沟段存在未完结处置联，不能整段同时分派</h4>
        <p>{{ lastIssue.message }}</p>
        <table class="data-table">
          <thead>
            <tr><th>阻塞联</th><th>占用区间</th><th>持联班组</th><th>状态</th><th>相交米数</th></tr>
          </thead>
          <tbody>
            <tr v-for="c in lastIssue.conflicts" :key="c.处置联编号">
              <td>{{ c.处置联编号 }}</td>
              <td>{{ c.沟编号 }} {{ c.起始米 }}-{{ c.截止米 }} 米</td>
              <td>{{ c.班组名称 }}（{{ c.指派班组 }}）</td>
              <td>{{ c.状态 }}</td>
              <td>{{ c.相交米数 }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="lastIssue.free_segments?.length">
          无争议、可独立施工分段：
          <strong v-for="seg in lastIssue.free_segments" :key="String(seg)" class="free-seg">
            {{ seg[0] }}-{{ seg[1] }} 米
          </strong>
          可就该分段另发一联。
        </p>
        <p v-else>该区间已全部被在办联占用，暂无无争议分段。</p>
      </div>
    </div>

    <!-- 2. 笔记受领入口 -->
    <div v-if="activeTab === 'claim'" class="panel">
      <h3>回到笔记的受领入口</h3>
      <form class="filter-bar" @submit.prevent="loadClaim">
        <label class="filter-item">
          <span>农事笔记 id</span>
          <input v-model.number="claimNoteId" data-testid="claim-note-id" type="number" required />
        </label>
        <button class="btn primary" data-testid="claim-load" type="button" @click="loadClaim">查看受领影响</button>
      </form>

      <div v-if="claim" data-testid="claim-result">
        <p>
          笔记 #{{ claim.note.id }}（{{ claim.note.记录日期 }}，{{ claim.requested_segment.沟编号 }}
          {{ claim.requested_segment.起始米 }}-{{ claim.requested_segment.截止米 }} 米）：
          <strong :class="claim.blocked ? 'error-text' : 'ok-text'">
            {{ claim.blocked ? '被已有待办处置联影响' : '当前无阻塞，可直接签出' }}
          </strong>
        </p>
        <div v-if="claim.blocked" class="block-box">
          <table class="data-table">
            <thead>
              <tr><th>影响来源待办联</th><th>占用区间</th><th>持联班组</th><th>状态</th><th>相交米数</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in claim.conflicts" :key="c.处置联编号">
                <td>{{ c.处置联编号 }}</td>
                <td>{{ c.起始米 }}-{{ c.截止米 }} 米</td>
                <td>{{ c.班组名称 }}</td>
                <td>{{ c.状态 }}</td>
                <td>{{ c.相交米数 }}</td>
              </tr>
            </tbody>
          </table>
          <p>
            可独立施工分段：
            <strong v-for="seg in claim.free_segments" :key="String(seg)" class="free-seg">
              {{ seg[0] }}-{{ seg[1] }} 米
            </strong>
          </p>
        </div>
        <div v-if="claim.related_orders.length" class="block-box">
          <h4>本笔观察已签出的处置联</h4>
          <ul class="plain-list">
            <li v-for="o in claim.related_orders" :key="o.处置联编号">
              {{ o.处置联编号 }}｜{{ o.沟编号 }} {{ o.起始米 }}-{{ o.截止米 }} 米｜
              {{ o.班组名称 }}｜{{ o.状态 }}
            </li>
          </ul>
        </div>
      </div>
    </div>

    <!-- 3. 耕耘台（班组视角） -->
    <div v-if="activeTab === 'board'" class="panel">
      <h3>耕耘台 · 班组现场作业</h3>
      <form class="filter-bar" @submit.prevent="loadBoard">
        <label class="filter-item">
          <span>班组编号</span>
          <input v-model="boardCrew" data-testid="board-crew" required list="crew-list" />
        </label>
        <button class="btn primary" data-testid="board-load" type="button" @click="loadBoard">进入耕耘台</button>
      </form>

      <div v-if="board" data-testid="board-result">
        <p>
          班组 {{ board.班组 }}：
          <strong :class="board.施工权限 ? 'ok-text' : 'error-text'">{{ board.权限说明 }}</strong>
        </p>
        <h4>我持有的联（可实办）</h4>
        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr>
              <th>处置联</th><th>田块/沟段</th><th>丈量区间</th><th>状态</th><th>实测</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="o in board.held_orders" :key="o.处置联编号" :data-testid="`held-${o.处置联编号}`">
              <td>{{ o.处置联编号 }}</td>
              <td>{{ o.田块编号 }} / {{ o.沟编号 }}</td>
              <td>{{ o.起始米 }}-{{ o.截止米 }} 米</td>
              <td>{{ o.状态 }}</td>
              <td>{{ o.实测起始米 ?? '—' }}-{{ o.实测截止米 ?? '—' }}</td>
              <td class="row-actions">
                <button
                  v-if="o.状态 === '待受领'"
                  class="link"
                  type="button"
                  :data-testid="`accept-${o.id}`"
                  @click="doAccept(o)"
                >
                  受领任务
                </button>
                <button
                  v-if="o.状态 === '施工中'"
                  class="link"
                  type="button"
                  :data-testid="`open-complete-${o.id}`"
                  @click="openComplete(o)"
                >
                  完工实测
                </button>
                <span v-else-if="o.状态 === '已完工'">已回填耕耘记录 #{{ o.关联耕耘记录 }}</span>
              </td>
            </tr>
            <tr v-if="!board.held_orders.length">
              <td colspan="6" class="empty-state">该班组当前没有持有的处置联</td>
            </tr>
          </tbody>
        </table></div>

        <h4>其他班组的联（仅可查看实际进度，不可代施工）</h4>
        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr><th>处置联</th><th>沟段</th><th>区间</th><th>持联班组</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="o in board.other_orders" :key="o.处置联编号" data-testid="other-order">
              <td>{{ o.处置联编号 }}</td>
              <td>{{ o.沟编号 }}</td>
              <td>{{ o.起始米 }}-{{ o.截止米 }} 米</td>
              <td>{{ o.指派班组 }}</td>
              <td>{{ o.状态 }}</td>
            </tr>
            <tr v-if="!board.other_orders.length">
              <td colspan="5" class="empty-state">暂无其他班组的联</td>
            </tr>
          </tbody>
        </table></div>
      </div>
    </div>

    <!-- 4. 重合观察归并 -->
    <div v-if="activeTab === 'merge'" class="panel">
      <h3>同沟重合观察归并（各笔保留，按时间与证据查证）</h3>
      <form class="filter-bar" @submit.prevent="loadMerge">
        <label class="filter-item">
          <span>田块编号（可选）</span>
          <input v-model="mergeField" data-testid="merge-field" placeholder="如 FIEL-W01" />
        </label>
        <button class="btn primary" data-testid="merge-load" type="button" @click="loadMerge">加载归并</button>
      </form>
      <div v-for="g in mergedGroups" :key="`${g.田块编号}-${g.沟编号}`" class="block-box" data-testid="merge-group">
        <h4>{{ g.田块编号 }} · {{ g.沟编号 }}（观察 {{ g.观察笔数 }} 笔，归并区间 {{ formatSegs(g.归并区间) }}）</h4>
        <ul class="plain-list">
          <li v-for="n in g.笔记" :key="String(n.id)">
            笔记 #{{ n.id }}｜{{ n.记录日期 }}｜{{ n.起始米 }}-{{ n.截止米 }} 米｜
            证据：{{ n.可实作证据 || '—' }}
          </li>
        </ul>
      </div>
    </div>

    <!-- 全部处置联清单 -->
    <div class="panel">
      <h3>处置联清单</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th v-for="col in columns" :key="col">{{ col }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="o in orders" :key="o.处置联编号" :data-testid="`order-row-${o.id}`">
            <td v-for="col in columns" :key="col">{{ o[col] ?? '—' }}</td>
          </tr>
          <tr v-if="!orders.length">
            <td :colspan="columns.length" class="empty-state">暂无处置联</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- 完工实测弹窗 -->
    <div v-if="completing" class="modal-backdrop" data-testid="complete-modal">
      <form class="modal" @submit.prevent="submitComplete">
        <h3>完工实测 · {{ completing.处置联编号 }}</h3>
        <p class="page-desc">
          {{ completing.沟编号 }} 丈量 {{ completing.起始米 }}-{{ completing.截止米 }} 米，
          持联班组 {{ completing.班组名称 }}
        </p>
        <label class="create-field">
          <span>实测起始米</span>
          <input v-model.number="completeForm.实测起始米" data-testid="complete-start" type="number" step="0.1" required />
        </label>
        <label class="create-field">
          <span>实测截止米</span>
          <input v-model.number="completeForm.实测截止米" data-testid="complete-end" type="number" step="0.1" required />
        </label>
        <label class="create-field">
          <span>可实作证据（影像编号/丈量单）</span>
          <input v-model="completeForm.完工证据" data-testid="complete-evidence" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="completing = null">取消</button>
          <button class="btn primary" data-testid="complete-submit" type="submit">提交完工实测</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  acceptDisposalOrder,
  completeDisposalOrder,
  fetchClaimEntry,
  fetchCrewBoard,
  fetchMergedObservations,
  issueDisposalOrder,
  listEntries,
} from '@/api/backend-service'
import type {
  ClaimEntry,
  CrewBoard,
  DisposalOrder,
  EntryRow,
  IssueResult,
} from '@/data/types'

const tabs = [
  { key: 'issue', label: '签出处置联' },
  { key: 'claim', label: '笔记受领入口' },
  { key: 'board', label: '耕耘台' },
  { key: 'merge', label: '重合观察归并' },
] as const

const columns = [
  '处置联编号', '来源笔记', '田块编号', '沟编号', '起始米', '截止米',
  '指派班组', '班组名称', '状态', '实测起始米', '实测截止米', '完工时间', '关联耕耘记录',
]

const activeTab = ref<(typeof tabs)[number]['key']>('issue')
const message = ref('')
const messageOk = ref(true)

const orders = ref<DisposalOrder[]>([])
const crews = ref<EntryRow[]>([])

const issueForm = ref({ 来源笔记: 1, 沟编号: '', 起始米: 0, 截止米: 0, 指派班组: '' })
const lastIssue = ref<IssueResult | null>(null)

const claimNoteId = ref<number>(2)
const claim = ref<ClaimEntry | null>(null)

const boardCrew = ref('CREW-01')
const board = ref<CrewBoard | null>(null)

const mergeField = ref('FIEL-W01')
const mergedGroups = ref<Awaited<ReturnType<typeof fetchMergedObservations>>['groups']>([])

const completing = ref<DisposalOrder | null>(null)
const completeForm = ref({ 实测起始米: 0, 实测截止米: 0, 完工证据: '' })

function notify(text: string, ok = true) {
  message.value = text
  messageOk.value = ok
}

async function reloadOrders() {
  const page = await listEntries('disposal')
  orders.value = page.items as unknown as DisposalOrder[]
}

async function reloadCrews() {
  const page = await listEntries('crew')
  crews.value = page.items
}

async function submitIssue() {
  lastIssue.value = null
  try {
    const result = await issueDisposalOrder({ ...issueForm.value })
    lastIssue.value = result
    notify(result.message, result.ok)
    if (result.ok) await reloadOrders()
  } catch (error) {
    notify(error instanceof Error ? error.message : '签出失败', false)
  }
}

async function loadClaim() {
  try {
    claim.value = await fetchClaimEntry(Number(claimNoteId.value))
  } catch (error) {
    notify(error instanceof Error ? error.message : '受领入口读取失败', false)
  }
}

async function loadBoard() {
  try {
    board.value = await fetchCrewBoard(boardCrew.value)
  } catch (error) {
    notify(error instanceof Error ? error.message : '耕耘台读取失败', false)
  }
}

async function doAccept(order: DisposalOrder) {
  try {
    const result = await acceptDisposalOrder(Number(order.id), boardCrew.value)
    notify(result.message, result.ok)
    if (result.ok) await loadBoard()
    await reloadOrders()
  } catch (error) {
    notify(error instanceof Error ? error.message : '受领失败', false)
  }
}

function openComplete(order: DisposalOrder) {
  completing.value = order
  completeForm.value = {
    实测起始米: Number(order.起始米),
    实测截止米: Number(order.截止米),
    完工证据: '',
  }
}

async function submitComplete() {
  if (!completing.value) return
  try {
    const result = await completeDisposalOrder(Number(completing.value.id), {
      班组编号: boardCrew.value,
      ...completeForm.value,
      幂等键: `${completing.value.id}-${Date.now()}`,
    })
    notify(
      result.duplicate ? `${result.message}（重复提交已留痕，历史未删除）` : result.message,
      result.ok,
    )
    completing.value = null
    if (result.ok) {
      await loadBoard()
      await reloadOrders()
    }
  } catch (error) {
    notify(error instanceof Error ? error.message : '完工登记失败', false)
  }
}

async function loadMerge() {
  try {
    const data = await fetchMergedObservations(mergeField.value || undefined)
    mergedGroups.value = data.groups
  } catch (error) {
    notify(error instanceof Error ? error.message : '归并读取失败', false)
  }
}

function formatSegs(segs: [number, number][]) {
  return segs.map((s) => `${s[0]}-${s[1]} 米`).join('，')
}

onMounted(async () => {
  await Promise.all([reloadOrders(), reloadCrews()])
  await loadMerge()
})
</script>

<style scoped>
.tab-row { display: flex; gap: 8px; flex-wrap: wrap; margin: 12px 0; }
.panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 16px; }
.panel h3 { margin: 0 0 12px; }
.panel h4 { margin: 14px 0 8px; }
.block-box { border: 1px solid #e3b3a0; background: #fdf6f2; border-radius: 8px; padding: 12px; margin-top: 12px; }
.free-seg { color: #175849; margin: 0 8px; }
.ok-text { color: #175849; }
.plain-list { margin: 6px 0; padding-left: 18px; }
.plain-list li { margin: 4px 0; font-size: 13px; }
</style>
