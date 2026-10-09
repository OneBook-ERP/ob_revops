<template>
	<Panel title="Exit criteria">
		<ul v-if="currentCriteria.length" class="flex flex-col gap-2">
			<li v-for="item in currentCriteria" :key="item.label" class="flex items-start gap-2">
				<span :class="['mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-xs', item.met ? 'bg-surface-green-3 text-ink-white' : 'border border-outline-gray-3']">
					{{ item.met ? '✓' : '' }}
				</span>
				<span :class="item.met ? 'text-ink-gray-5 line-through' : 'text-ink-gray-8'">{{ item.label }}</span>
			</li>
		</ul>
		<p v-else class="text-ink-gray-5">No criteria for this stage.</p>

		<details class="mt-4 text-sm">
			<summary class="cursor-pointer select-none text-ink-gray-5">All stages</summary>
			<div v-for="(items, stage) in view.checklist" :key="stage" class="mt-3">
				<div class="font-medium text-ink-gray-7">{{ stage }}</div>
				<ul class="mt-1 flex flex-col gap-1">
					<li v-for="item in items" :key="item.label" :class="item.met ? 'text-ink-green-3' : 'text-ink-gray-5'">
						{{ item.met ? '✓' : '○' }} {{ item.label }}
					</li>
				</ul>
			</div>
		</details>

		<details v-if="view.history.length" class="mt-3 text-sm">
			<summary class="cursor-pointer select-none text-ink-gray-5">Time in each stage</summary>
			<ul class="mt-2 flex flex-col gap-1">
				<li v-for="(row, index) in view.history" :key="index" class="flex justify-between gap-2">
					<span class="text-ink-gray-7">{{ row.status }}</span>
					<span class="tabular-nums text-ink-gray-5">{{ row.days === null ? 'now' : `${row.days} d` }}</span>
				</li>
			</ul>
		</details>
	</Panel>
</template>

<script setup>
import { computed } from 'vue'
import Panel from '@/revops/sales/Panel.vue'

const props = defineProps({ view: { type: Object, required: true } })
const currentCriteria = computed(() => props.view.checklist[props.view.deal.status] || [])
</script>
