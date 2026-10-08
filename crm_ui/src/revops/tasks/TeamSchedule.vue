<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Team Schedule</span>
					<span class="text-sm text-ink-gray-5">{{ rangeLabel }}</span>
				</div>
			</template>
			<template #right-header>
				<Button variant="ghost" label="‹" :aria-label="isWeek ? 'Previous week' : 'Previous day'" @click="shift(-1)" />
				<Button label="Today" @click="goTo({ date: undefined })" />
				<Button variant="ghost" label="›" :aria-label="isWeek ? 'Next week' : 'Next day'" @click="shift(1)" />
				<Button :label="isWeek ? 'Day' : 'Week'" @click="goTo({ view: isWeek ? undefined : 'week' })" />
			</template>
		</LayoutHeader>

		<p v-if="view.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">{{ view.error.message }}</p>
		<div v-else class="min-h-0 flex-1 overflow-auto p-5">
			<p v-if="view.loaded && !people.length" class="text-base text-ink-gray-5">Nobody on the team yet. People need an Employee record to show here.</p>
			<table v-else class="w-full border-separate border-spacing-0 text-base">
				<thead>
					<tr>
						<th class="sticky left-0 z-10 w-64 border-b border-outline-gray-2 bg-surface-white px-3 py-2 text-left text-sm font-medium text-ink-gray-5">Person</th>
						<th v-for="day in dates" :key="day" class="border-b border-outline-gray-2 px-3 py-2 text-left text-sm font-medium text-ink-gray-5">
							{{ dayLabel(day) }}
						</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="person in people" :key="person.user" class="align-top">
						<td class="sticky left-0 z-10 border-b border-outline-gray-1 bg-surface-white px-3 py-3">
							<p class="font-medium text-ink-gray-9">{{ person.full_name || person.user }}</p>
							<p class="mt-0.5 text-sm text-ink-gray-5">
								CRM {{ person.crm_open }} open<span v-if="person.crm_overdue" class="text-ink-red-4"> · {{ person.crm_overdue }} overdue</span>
							</p>
							<p class="text-sm text-ink-gray-5">
								Internal {{ person.open_count }} open<span v-if="person.overdue_count" class="text-ink-red-4"> · {{ person.overdue_count }} overdue</span><span v-if="person.unscheduled_count"> · {{ person.unscheduled_count }} unplanned</span>
							</p>
						</td>
						<td v-for="day in person.days" :key="day.date" class="min-w-36 border-b border-outline-gray-1 px-3 py-3">
							<div :title="`${formatDuration(day.booked_minutes)} booked of ${formatDuration(day.capacity_minutes)}`">
								<div class="h-1.5 overflow-hidden rounded bg-surface-gray-2">
									<div :class="['h-full', load(day.booked_minutes, day.capacity_minutes).tone]" :style="{ width: `${load(day.booked_minutes, day.capacity_minutes).share * 100}%` }" />
								</div>
								<p class="mt-1 text-sm tabular-nums text-ink-gray-6">
									{{ formatDuration(day.booked_minutes) }}<template v-if="day.capacity_minutes"> / {{ formatDuration(day.capacity_minutes) }}</template><template v-else> · day off</template>
								</p>
							</div>
							<ul v-if="!isWeek" class="mt-2 flex flex-col gap-1">
								<li v-for="block in day.blocks" :key="block.name" class="truncate rounded bg-surface-gray-1 px-1.5 py-0.5 text-sm text-ink-gray-8">
									<span class="tabular-nums text-ink-gray-5">{{ formatTime(block.from_time) }}–{{ formatTime(block.to_time) }}</span>
									{{ block.title }}<span v-if="block.project_name" class="text-ink-gray-5"> · {{ block.project_name }}</span>
								</li>
							</ul>
							<p v-else-if="day.blocks.length" class="text-xs text-ink-gray-5">{{ day.blocks.length }} {{ day.blocks.length === 1 ? 'block' : 'blocks' }}</p>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { useQuery } from '@/revops/useQuery'
import { addDays, formatDate, formatTime, parseDate, todayISO } from '@/revops/design/dates'
import { formatDuration } from '@/revops/design/schedule'
import { load } from './options'

const route = useRoute()
const router = useRouter()
const isWeek = computed(() => route.query.view === 'week')
const anchor = computed(() => route.query.date || todayISO())
const start = computed(() => {
	if (!isWeek.value) return anchor.value
	const day = parseDate(anchor.value)
	return addDays(anchor.value, -((day.getDay() + 6) % 7))
})

const view = useQuery('ob_revops.tasks.team.get_team_view', () => ({
	start: start.value,
	days: isWeek.value ? 7 : 1,
	team: route.query.team,
}))
const people = computed(() => view.data?.people || [])
const dates = computed(() => view.data?.dates || [])
const rangeLabel = computed(() =>
	isWeek.value ? `Week of ${formatDate(start.value, { day: 'numeric', month: 'long' })}` : dayLabel(start.value),
)

function dayLabel(value) {
	return parseDate(value).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
}

function goTo(query) {
	router.replace({ query: { ...route.query, ...query } })
}

function shift(direction) {
	goTo({ date: addDays(start.value, direction * (isWeek.value ? 7 : 1)) })
}
</script>
