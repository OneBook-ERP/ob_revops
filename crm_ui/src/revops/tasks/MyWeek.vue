<template>
	<div class="min-h-0 flex-1 overflow-y-auto p-4">
		<p v-if="week.error" class="rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">{{ week.error.message }}</p>
		<div v-else class="grid gap-3 md:grid-cols-7">
			<section
				v-for="day in week.data?.days || []"
				:key="day.date"
				:class="['flex min-h-40 flex-col rounded-md border p-3', day.date === today ? 'border-outline-gray-4' : 'border-outline-gray-2']"
			>
				<button type="button" class="text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3" @click="$emit('open-day', day.date)">
					<span class="block text-base font-semibold text-ink-gray-8">{{ weekday(day.date) }}</span>
					<span class="block text-sm text-ink-gray-5">{{ formatDate(day.date) }}</span>
				</button>
				<div class="mt-2" :title="`${formatDuration(day.booked_minutes)} booked of ${formatDuration(day.capacity_minutes)}`">
					<div class="h-1.5 overflow-hidden rounded bg-surface-gray-2">
						<div :class="['h-full', load(day.booked_minutes, day.capacity_minutes).tone]" :style="{ width: `${load(day.booked_minutes, day.capacity_minutes).share * 100}%` }" />
					</div>
					<p class="mt-1 text-xs tabular-nums text-ink-gray-5">
						{{ formatDuration(day.booked_minutes) }}<template v-if="day.capacity_minutes"> / {{ formatDuration(day.capacity_minutes) }}</template>
						<template v-else> · day off</template>
					</p>
				</div>
				<ul class="mt-2 flex flex-col gap-1">
					<li v-for="block in day.blocks" :key="block.name" :class="['truncate rounded border-l-2 px-1.5 py-0.5 text-sm', KIND[block.kind]]">
						<span class="tabular-nums text-ink-gray-5">{{ formatTime(block.from_time) }}</span> {{ block.title }}
					</li>
				</ul>
				<template v-if="day.tasks.length">
					<h3 class="mt-3 text-xs font-medium uppercase tracking-wide text-ink-gray-5">Due</h3>
					<ul class="mt-1 flex flex-col gap-1">
						<li v-for="task in day.tasks" :key="task.name" class="text-sm text-ink-gray-8">
							<span class="tabular-nums text-ink-gray-5">{{ task.time }}</span> {{ task.title }}
							<span v-if="task.about" class="block truncate text-xs text-ink-gray-5">{{ task.about }}</span>
						</li>
					</ul>
				</template>
			</section>
		</div>
	</div>
</template>

<script setup>
import { useQuery } from '@/revops/useQuery'
import { formatDate, formatTime, parseDate, todayISO } from '@/revops/design/dates'
import { formatDuration } from '@/revops/design/schedule'
import { load } from './options'

const props = defineProps({ date: { type: String, required: true } })
defineEmits(['open-day'])

const KIND = {
	crm: 'border-blue-500 bg-surface-blue-1',
	task: 'border-violet-500 bg-surface-violet-1',
	own: 'border-gray-400 bg-surface-gray-1',
}
const today = todayISO()
const week = useQuery('ob_revops.tasks.week.get_week', () => ({ date: props.date }))
const weekday = (value) => parseDate(value).toLocaleDateString(undefined, { weekday: 'short' })
</script>
