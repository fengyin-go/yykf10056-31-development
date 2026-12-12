<template>
  <WorkbenchView module-key="note">
    <template #extra>
      <section class="claim-entry panel" data-testid="note-claim-entry">
        <h3>处置受领入口</h3>
        <p class="page-desc">
          选中一笔带沟段丈量的积水观察，查看它是否被已有待办处置联影响，
          以及还有哪些无争议分段可独立签联。
        </p>
        <form class="filter-bar" @submit.prevent="load">
          <label class="filter-item">
            <span>农事笔记 id</span>
            <input v-model.number="noteId" data-testid="note-claim-id" type="number" required />
          </label>
          <button class="btn primary" data-testid="note-claim-load" type="button" @click="load">
            查看受领影响
          </button>
          <RouterLink class="btn" to="/disposal">前往耕耘处置联</RouterLink>
        </form>

        <div v-if="result" data-testid="note-claim-result">
          <p>
            {{ result.requested_segment.沟编号 }}
            {{ result.requested_segment.起始米 }}-{{ result.requested_segment.截止米 }} 米：
            <strong :class="result.blocked ? 'error-text' : 'ok-text'">
              {{ result.blocked ? '被以下待办处置联阻塞' : '当前无阻塞' }}
            </strong>
          </p>
          <ul v-if="result.blocked" class="plain-list">
            <li v-for="c in result.conflicts" :key="c.处置联编号">
              {{ c.处置联编号 }}｜{{ c.起始米 }}-{{ c.截止米 }} 米｜
              {{ c.班组名称 }}（{{ c.指派班组 }}）｜状态 {{ c.状态 }}｜相交 {{ c.相交米数 }} 米
            </li>
          </ul>
          <p v-if="result.free_segments.length">
            无争议可独立施工分段：
            <strong v-for="seg in result.free_segments" :key="String(seg)" class="free-seg">
              {{ seg[0] }}-{{ seg[1] }} 米
            </strong>
          </p>
        </div>
      </section>
    </template>
  </WorkbenchView>
</template>

<script setup lang="ts">
import { ref } from 'vue'

import WorkbenchView from '@/views/WorkbenchView.vue'
import { fetchClaimEntry } from '@/api/backend-service'
import type { ClaimEntry } from '@/data/types'

const noteId = ref(2)
const result = ref<ClaimEntry | null>(null)

async function load() {
  result.value = await fetchClaimEntry(Number(noteId.value))
}
</script>

<style scoped>
.panel { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-top: 18px; }
.panel h3 { margin: 0 0 8px; }
.plain-list { margin: 6px 0; padding-left: 18px; }
.plain-list li { margin: 4px 0; font-size: 13px; }
.free-seg { color: #175849; margin: 0 8px; }
.ok-text { color: #175849; }
</style>
