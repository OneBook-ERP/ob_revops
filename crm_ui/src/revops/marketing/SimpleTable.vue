<template>
	<div class="overflow-x-auto rounded-lg border border-outline-gray-2">
		<table class="w-full border-separate border-spacing-0 text-base">
			<thead>
				<tr class="text-left text-sm text-ink-gray-5">
					<th v-for="c in columns" :key="c.key" scope="col" :class="['border-b border-outline-gray-2 px-3 py-2 font-medium', c.num && 'text-right']">{{ c.label }}</th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="row in rows" :key="row[rowKey]" class="hover:bg-surface-gray-1">
					<td v-for="(c, index) in columns" :key="c.key" :class="['border-b border-outline-gray-1 px-3 py-2 text-ink-gray-8', c.num && 'text-right tabular-nums']">
						<router-link v-if="index === 0 && link" :to="link(row)" class="font-medium text-ink-gray-9 hover:underline">{{ show(c, row) }}</router-link>
						<template v-else>{{ show(c, row) }}</template>
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>

<script setup>
// columns: [{ key, label, format?, num? }]; link: row => route for the first cell.
defineProps({ columns: { type: Array, required: true }, rows: { type: Array, required: true }, rowKey: { type: String, default: 'name' }, link: { type: Function, default: null } })

function show(column, row) {
	const value = row[column.key]
	if (column.format) return column.format(value, row)
	return value === null || value === undefined || value === '' ? '—' : value
}
</script>
