<template>
	<li
		:draggable="!locked"
		:class="['rounded-md border p-2.5', carried ? 'border-outline-amber-2 bg-surface-amber-1' : 'border-outline-gray-2 bg-surface-white', locked ? '' : 'cursor-grab active:cursor-grabbing']"
		@dragstart="$emit('drag', $event)"
		@dragend="$emit('dragend')"
	>
		<div class="flex items-start gap-2">
			<input
				v-if="item.doctype === 'CRM Task' && !locked"
				type="checkbox"
				class="mt-1 rounded border-outline-gray-3"
				:aria-label="`Mark ${item.title} done`"
				@change="$emit('done', $event)"
			/>
			<a :href="item.route" target="_blank" rel="noopener" class="min-w-0 flex-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3">
				<span class="block text-base font-medium leading-snug text-ink-gray-9">{{ item.title }}</span>
				<span class="block truncate text-sm text-ink-gray-5">{{ item.subtitle }}</span>
			</a>
		</div>
		<div class="mt-2 flex items-center gap-1.5">
			<span class="rounded bg-surface-gray-2 px-1.5 py-0.5 text-xs text-ink-gray-6">{{ formatDuration(item.minutes) }}</span>
			<Badge v-if="due" :theme="due.tone" :label="due.label" />
			<Dropdown v-if="!locked" class="ml-auto" :options="slots">
				<Button variant="ghost" label="Schedule" />
			</Dropdown>
		</div>
	</li>
</template>

<script setup>
import { computed } from 'vue'
import { Badge, Button, Dropdown } from 'frappe-ui'
import { dueInfo } from '@/revops/design/dates'
import { clockLabel, formatDuration } from '@/revops/design/schedule'

const props = defineProps({
	item: { type: Object, required: true },
	date: { type: String, required: true },
	locked: { type: Boolean, default: false },
	carried: { type: Boolean, default: false },
})
const emit = defineEmits(['drag', 'dragend', 'schedule', 'done'])

const due = computed(() => dueInfo(props.item.due, props.date))
const slots = [9, 10, 11, 12, 14, 15, 16, 17].map((hour) => ({
	label: clockLabel(hour * 60),
	onClick: () => emit('schedule', hour * 60),
}))
</script>
