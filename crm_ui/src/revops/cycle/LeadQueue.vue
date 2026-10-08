<template>
	<p v-if="state.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ state.error.message }}</p>
	<p v-else-if="state.loaded && !rows.length" class="rounded-md border border-dashed border-outline-gray-2 p-4 text-center text-sm text-ink-gray-5">
		{{ empty }}
	</p>
	<table v-else class="w-full text-sm">
		<thead>
			<tr>
				<th v-for="column in columns" :key="column.key" class="border-b border-outline-gray-2 px-3 py-2 text-left font-medium text-ink-gray-5">
					{{ column.label }}
				</th>
			</tr>
		</thead>
		<tbody>
			<tr v-for="row in rows" :key="row.name" class="cursor-pointer hover:bg-surface-gray-1" @click="emit('open', row)">
				<td v-for="column in columns" :key="column.key" class="border-b border-outline-gray-1 px-3 py-2 text-ink-gray-8">
					<Badge v-if="column.badge && row[column.key]" :theme="SLA_THEME[row[column.key]] || 'gray'" :label="row[column.key]" />
					<template v-else>{{ column.format ? column.format(row[column.key]) : row[column.key] || (column.key === 'lead_name' ? row.name : '—') }}</template>
				</td>
			</tr>
		</tbody>
	</table>
</template>

<script setup>
// A list of leads from a cycle queue. Props: state (a useQuery state), rows,
// columns [{ key, label, format?, badge? }], empty (message). Emits open(row).
import { Badge } from 'frappe-ui'
import { SLA_THEME } from './format'

defineProps({
	state: { type: Object, required: true },
	rows: { type: Array, required: true },
	columns: { type: Array, required: true },
	empty: { type: String, default: 'Nothing here.' },
})
const emit = defineEmits(['open'])
</script>
