<template>
	<div class="overflow-x-auto rounded-md border border-outline-gray-1">
		<table class="w-full min-w-max text-base">
			<thead class="bg-surface-gray-1 text-sm text-ink-gray-5">
				<tr>
					<th
						v-for="col in columns"
						:key="col.key"
						scope="col"
						:class="['px-3 py-2 font-medium', isText(col) ? 'text-left' : 'text-right']"
						:title="col.hint"
					>
						{{ col.label }}
					</th>
				</tr>
			</thead>
			<tbody>
				<tr v-if="!rows?.length">
					<td :colspan="columns.length" class="px-3 py-6 text-center text-sm text-ink-gray-5">{{ empty }}</td>
				</tr>
				<tr v-for="(row, i) in rows" :key="i" class="border-t border-outline-gray-1 text-ink-gray-8">
					<td
						v-for="col in columns"
						:key="col.key"
						:class="['px-3 py-1.5', isText(col) ? 'text-left' : 'text-right tabular-nums']"
					>
						<router-link
							v-if="col.link && col.link(row)"
							:to="col.link(row)"
							class="text-ink-gray-9 underline decoration-outline-gray-3 underline-offset-2 hover:decoration-ink-gray-9"
						>
							{{ show(col, row) }}
						</router-link>
						<template v-else>{{ show(col, row) }}</template>
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>

<script setup>
import { FORMATS } from '../format'

defineProps({
	// [{ key, label, format ('text' | 'num' | 'inr' | 'pct' | …), link?(row) → route, hint? }]
	columns: { type: Array, required: true },
	rows: { type: Array, default: () => [] },
	empty: { type: String, default: 'No data yet.' },
})

function isText(col) {
	return !col.format || col.format === 'text'
}

function show(col, row) {
	const value = col.value ? col.value(row) : row[col.key]
	return FORMATS[col.format || 'text'](value)
}
</script>
