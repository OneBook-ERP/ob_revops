<template>
	<div class="h-72 min-w-0 rounded-md border border-outline-gray-1 bg-surface-base">
		<AxisChart v-if="data.length" :config="config" />
		<p v-else class="flex h-full items-center justify-center text-sm text-ink-gray-5">No data yet.</p>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { AxisChart } from '@/revops/compat'

const props = defineProps({
	title: { type: String, required: true },
	rows: { type: Array, default: () => [] },
	x: { type: String, required: true },
	// [{ key, label }] — one measure per chart unless they share a unit.
	series: { type: Array, required: true },
	stacked: { type: Boolean, default: false },
	horizontal: { type: Boolean, default: false },
	type: { type: String, default: 'bar' },
})

// AxisChart reads each series from the data column of the same name, so rows
// are re-keyed by the series label (which is also what the legend shows).
const data = computed(() =>
	(props.rows || []).map((row) => {
		const out = { [props.x]: row[props.x] }
		for (const s of props.series) out[s.label] = row[s.key] ?? 0
		return out
	}),
)

const config = computed(() => ({
	data: data.value,
	title: props.title,
	xAxis: { key: props.x, type: 'category' },
	yAxis: {},
	swapXY: props.horizontal,
	stacked: props.stacked,
	series: props.series.map((s) => ({ name: s.label, type: props.type })),
}))
</script>
