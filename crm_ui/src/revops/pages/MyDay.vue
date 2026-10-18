<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">My Day</span>
					<span class="text-sm text-ink-gray-5">{{ subtitle }}</span>
				</div>
			</template>
			<template #right-header>
				<Button variant="ghost" label="‹" aria-label="Previous day" @click="shift(isWeek ? -7 : -1)" />
				<Button :label="isToday ? 'Today' : 'Back to today'" :disabled="isToday" @click="goTo(null)" />
				<Button variant="ghost" label="›" aria-label="Next day" @click="shift(isWeek ? 7 : 1)" />
				<Button :label="isWeek ? 'Day' : 'Week'" @click="router.replace({ query: { ...route.query, view: isWeek ? undefined : 'week' } })" />
				<span v-if="submitted" class="rounded bg-surface-green-2 px-2 py-1 text-sm text-ink-green-3">
					Submitted · {{ submitted.name }} · {{ formatDuration(totalHours * 60) }}
				</span>
				<template v-else>
					<Button label="New task" @click="newTaskOpen = true" />
					<Button label="Log time" @click="openEntry(null)" />
					<Button
						variant="solid"
						:label="`Submit day · ${formatDuration(totalHours * 60)}`"
						:disabled="!timesheetRows.length || !hasEmployee"
						:title="hasEmployee ? '' : 'You need an Employee record before you can submit a timesheet.'"
						@click="submitOpen = true"
					/>
				</template>
			</template>
		</LayoutHeader>

		<p v-if="state.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
			{{ state.error.message }}
		</p>

		<MyWeek v-else-if="isWeek" :date="date" @open-day="(day) => router.replace({ query: { date: day } })" />
		<div v-else class="grid min-h-0 flex-1 grid-rows-[auto_minmax(0,1fr)] lg:grid-cols-[22rem_minmax(0,1fr)] lg:grid-rows-1">
			<aside
				:class="['max-h-80 overflow-y-auto border-b p-4 lg:max-h-none lg:border-b-0 lg:border-r', removing ? 'border-outline-green-2 bg-surface-green-1' : 'border-outline-gray-2']"
				@dragover="onAsideDragOver"
				@dragleave="onAsideDragLeave"
				@drop.prevent="onAsideDrop"
			>
				<p class="mb-4 text-sm text-ink-gray-5">{{ hint }}</p>
				<p v-if="state.loaded && !waitingCount" class="rounded-md border border-dashed border-outline-gray-2 px-3 py-4 text-center text-sm text-ink-gray-4">
					Nothing waiting for a time.
				</p>
				<section v-for="group in visibleGroups" :key="group.key" class="mb-5">
					<h2 class="flex items-baseline gap-2 text-base font-semibold text-ink-gray-8">
						{{ group.label }}
						<span class="text-sm font-normal tabular-nums text-ink-gray-5">{{ group.items.length }}</span>
					</h2>
					<p v-if="group.hint" class="mb-2 text-sm text-ink-gray-5">{{ group.hint }}</p>
					<ul class="mt-2 flex flex-col gap-2">
						<ItemCard
							v-for="item in group.items"
							:key="`${item.doctype}:${item.name}`"
							:item="item"
							:date="date"
							:locked="locked"
							:carried="group.key === 'carried_over'"
							@drag="startDrag($event, { item })"
							@dragend="endDrag"
							@schedule="(startMin) => scheduleItem(item, startMin)"
							@done="(event) => completeTask(item, event)"
						/>
					</ul>
				</section>
			</aside>

			<div ref="timelineRef" class="min-h-0 overflow-y-auto">
				<!-- Drops are handled here, not on the hour rows: blocks sit on top of
				the rows, so a drop over a block (moving one half an hour) never
				reached a row. Events from blocks bubble up to this container. -->
				<div
					ref="gridRef"
					class="relative"
					:style="{ height: `${HOURS.length * HOUR_PX}px` }"
					role="list"
					aria-label="Timeline"
					@dragover.prevent="onTimelineDragOver"
					@dragleave="onTimelineDragLeave"
					@drop.prevent="onTimelineDrop"
				>
					<div
						v-for="hour in HOURS"
						:key="hour"
						:class="['absolute inset-x-0 flex border-t border-outline-gray-1', dropHour === hour && 'bg-surface-gray-2']"
						:style="{ top: `${(hour - START_HOUR) * HOUR_PX}px`, height: `${HOUR_PX}px` }"
					>
						<span class="w-16 shrink-0 pr-3 pt-1 text-right text-sm tabular-nums text-ink-gray-4">{{ clockLabel(hour * 60) }}</span>
					</div>

					<div v-if="nowTop !== null" class="pointer-events-none absolute left-16 right-0 z-10 flex items-center" :style="{ top: `${nowTop}px` }" aria-hidden="true">
						<span class="-ml-1 size-2 rounded-full bg-red-500" />
						<span class="h-0.5 flex-1 bg-red-500" />
					</div>

					<article
						v-for="block in blocks"
						:key="block.record.name"
						role="listitem"
						tabindex="0"
						:draggable="!locked && resize.preview?.id !== block.record.name"
						:class="['group absolute cursor-pointer overflow-hidden rounded-md border-l-4 px-2 py-1 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-4', blockClass(block.record)]"
						:style="block.style"
						@dragstart="startDrag($event, { block: block.record })"
						@dragend="endDrag"
						@click="openBlock(block.record)"
						@keydown.enter="openBlock(block.record)"
					>
						<p v-if="block.compact" class="truncate text-sm">
							<span class="font-medium text-ink-gray-9">{{ block.title }}</span>
							<span class="text-ink-gray-6"> · {{ formatTime(block.start) }}–{{ formatTime(block.end) }}</span>
						</p>
						<template v-else>
							<p class="truncate text-base font-medium text-ink-gray-9">{{ block.title }}</p>
							<p class="truncate text-sm text-ink-gray-6">{{ formatTime(block.start) }}–{{ formatTime(block.end) }} · {{ block.subtitle }}</p>
						</template>
						<button
							v-if="!locked && block.minutes > 30"
							type="button"
							class="absolute right-1 top-1 rounded bg-surface-white/80 px-1 text-xs text-ink-gray-6 opacity-0 transition-opacity hover:text-ink-gray-9 focus-visible:opacity-100 group-hover:opacity-100"
							title="Stopped part way — split this sitting"
							@click.stop="splitAt(block)"
						>
							Split
						</button>
						<span
							v-if="!locked"
							class="absolute inset-x-0 bottom-0 h-2 cursor-ns-resize"
							title="Drag to change how long this took"
							@pointerdown.stop.prevent="startResize($event, block)"
							@click.stop
						/>
					</article>
				</div>
			</div>
		</div>

		<TimeEntryDialog
			v-model:open="entryOpen"
			:block="editingBlock"
			:date="date"
			:activity-types="day.data?.activity_types || []"
			:default-activity-type="state.data?.settings?.crm_activity_type || day.data?.default_activity_type"
			@saved="reload"
		/>
		<NewTaskDialog v-model:open="newTaskOpen" @created="reload" />
		<SubmitDayDialog v-model:open="submitOpen" :date="date" :rows="timesheetRows" :total-hours="totalHours" @submitted="reload" />
		<CompleteTaskDialog v-model:open="completing.open" :task="completing.item" @completed="completing.done = true" @update:open="onCompleteClosed" />
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, toast } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import ItemCard from '@/revops/components/ItemCard.vue'
import CompleteTaskDialog from '@/revops/tasks/CompleteTaskDialog.vue'
import NewTaskDialog from '@/revops/tasks/NewTaskDialog.vue'
import { globalStore } from '@/stores/global'
import MyWeek from '@/revops/tasks/MyWeek.vue'
import SubmitDayDialog from '@/revops/components/SubmitDayDialog.vue'
import TimeEntryDialog from '@/revops/components/TimeEntryDialog.vue'
import { call } from '@/revops/api'
import { useQuery } from '@/revops/useQuery'
import { useBlockResize } from '@/revops/useBlockResize'
import { addDays, formatTime, parseDate, siteNow, toISODateTime, todayISO } from '@/revops/design/dates'
import { atMinutes, blockDuration, clockLabel, formatDuration, minutesOfDay } from '@/revops/design/schedule'

const START_HOUR = 7
const END_HOUR = 21
const HOUR_PX = 64
const DAY_MINUTES = (END_HOUR - START_HOUR + 1) * 60
const HOURS = Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, index) => START_HOUR + index)
const GROUPS = [
	{ key: 'carried_over', label: 'Carried over', hint: 'Booked on an earlier day and still open. Give it a time again.' },
	{ key: 'crm_tasks', label: 'CRM tasks' },
	{ key: 'follow_ups', label: 'Follow-ups', hint: 'Nurture leads to revisit and stalled deals to chase.' },
	{ key: 'new_leads', label: 'New leads to contact' },
	{ key: 'closing_soon', label: 'Closing soon' },
	{ key: 'internal_tasks', label: 'Project tasks' },
]

const route = useRoute()
const router = useRouter()

// "Today" is re-read every minute and on focus, so a tab left open overnight moves on.
const today = ref(todayISO())
const now = ref(siteNow())
const date = computed(() => route.query.date || today.value)
const isToday = computed(() => date.value === today.value)

const newTaskOpen = ref(false)
const state = useQuery('ob_revops.api.my_day.get_day', () => ({ date: date.value }))
const day = useQuery('ob_projects.api.timesheets.get_day', () => ({ date: date.value }))

const timesheetRows = computed(() => day.data?.rows || [])
const totalHours = computed(() => day.data?.total_hours || 0)
const submitted = computed(() => day.data?.timesheet || null)
const hasEmployee = computed(() => Boolean(day.data?.employee))
// A submitted day is a record of what happened, so it stops being editable here.
const locked = computed(() => Boolean(submitted.value))

const visibleGroups = computed(() =>
	GROUPS.map((group) => ({ ...group, items: state.data?.groups?.[group.key] || [] })).filter((group) => group.items.length),
)
const waitingCount = computed(() => visibleGroups.value.reduce((sum, group) => sum + group.items.length, 0))

const removing = ref(false)
const hint = computed(() => {
	if (locked.value) return 'This day is submitted. Corrections are made in Desk.'
	if (removing.value) return 'Drop here to take it off the timeline.'
	return 'Drag a card onto the timeline, or drag a block back here to take it off.'
})

const subtitle = computed(() => {
	const label = parseDate(date.value).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
	const count = state.data?.blocks?.length || 0
	const logged = totalHours.value ? ` · ${formatDuration(totalHours.value * 60)} logged` : ''
	return `${label} · ${count} ${count === 1 ? 'block' : 'blocks'}${logged}`
})

const resize = useBlockResize({
	axis: 'y',
	minutesPerPixel: () => 60 / HOUR_PX,
	save: ({ item, startMin, endMin }) => moveBlock(item, startMin, endMin),
})

const blocks = computed(() => {
	const timed = (state.data?.blocks || [])
		.map((record) => {
			const start = parseDate(record.from_time)
			let end = parseDate(record.to_time)
			// While its edge is being dragged the block follows the pointer, not what is saved.
			if (resize.preview?.id === record.name) {
				end = new Date(start)
				end.setHours(0, resize.preview.endMin, 0, 0)
			}
			return {
				record,
				start,
				end,
				minutes: Math.round((end - start) / 60000),
				title: record.subject || record.title,
				subtitle: record.reference_doctype?.replace('CRM ', '') || record.project_name || record.activity_type || 'Your own time',
			}
		})
		.sort((a, b) => a.start - b.start)

	assignLanes(timed)

	return timed.map((block) => {
		// Only the part inside the hours drawn shows; a block wholly outside them
		// sits on the nearest edge so it can still be opened and moved.
		const from = clampToDay(minutesFromStart(block.start))
		const to = clampToDay(minutesFromStart(block.end))
		const height = Math.max(26, ((to - from) * HOUR_PX) / 60 - 2)
		const top = Math.min((from * HOUR_PX) / 60, (DAY_MINUTES * HOUR_PX) / 60 - height)
		return {
			...block,
			compact: height < 40,
			style: {
				top: `${top}px`,
				height: `${height}px`,
				left: `calc(4.5rem + (100% - 5.25rem) * ${block.lane / block.laneCount})`,
				width: `calc((100% - 5.25rem) / ${block.laneCount} - 4px)`,
			},
		}
	})
})

const nowTop = computed(() => {
	if (!isToday.value) return null
	const minutes = minutesFromStart(now.value)
	return minutes < 0 || minutes > DAY_MINUTES ? null : minutes * (HOUR_PX / 60)
})

const dropHour = ref(null)
const timelineRef = ref(null)
const gridRef = ref(null)
const dragging = ref(null)
const entryOpen = ref(false)
const editingBlock = ref(null)
const submitOpen = ref(false)

function minutesFromStart(value) {
	return (value.getHours() - START_HOUR) * 60 + value.getMinutes()
}

function clampToDay(minutes) {
	return Math.min(Math.max(minutes, 0), DAY_MINUTES)
}

/** Side by side only where work overlaps: lanes are counted per cluster of blocks
 * that overlap directly or through each other, so one clash narrows only itself. */
function assignLanes(sorted) {
	let cluster = []
	let lanesEnd = []
	let clusterEnd = null
	const close = () => cluster.forEach((block) => (block.laneCount = lanesEnd.length))
	for (const block of sorted) {
		if (clusterEnd !== null && block.start >= clusterEnd) {
			close()
			cluster = []
			lanesEnd = []
			clusterEnd = null
		}
		let lane = lanesEnd.findIndex((end) => end <= block.start)
		if (lane === -1) lane = lanesEnd.length
		lanesEnd[lane] = block.end
		block.lane = lane
		cluster.push(block)
		if (clusterEnd === null || block.end > clusterEnd) clusterEnd = block.end
	}
	close()
}

function blockClass(record) {
	if (record.reference_doctype) return 'border-blue-500 bg-surface-blue-1'
	if (record.task) return 'border-violet-500 bg-surface-violet-1'
	return 'border-gray-400 bg-surface-gray-1'
}

function reload() {
	state.reload()
	day.reload()
}

function openBlock(record) {
	if (record.route) return window.open(record.route, '_blank', 'noopener')
	openEntry(record)
}

function openEntry(record) {
	if (locked.value) return
	editingBlock.value = record
	entryOpen.value = true
}

function startDrag(event, payload) {
	if (locked.value || payload.block?.locked) return event.preventDefault()
	dragging.value = payload
	event.dataTransfer.setData('text/plain', payload.block?.name || payload.item.name)
	event.dataTransfer.effectAllowed = 'move'
}

// A drag cancelled with Escape or dropped outside fires no drop; without this the
// stale card would be booked by the next drop on the timeline.
function endDrag() {
	dragging.value = null
	removing.value = false
	dropHour.value = null
}

function onAsideDragOver(event) {
	if (locked.value || !dragging.value?.block) return
	event.preventDefault()
	event.dataTransfer.dropEffect = 'move'
	removing.value = true
}

function onAsideDragLeave(event) {
	if (!event.currentTarget.contains(event.relatedTarget)) removing.value = false
}

function onAsideDrop() {
	const payload = dragging.value
	removing.value = false
	dragging.value = null
	if (payload?.block) removeBlock(payload.block)
}

/** The half hour under the pointer, in minutes from midnight. */
function minuteAt(event) {
	const offset = event.clientY - gridRef.value.getBoundingClientRect().top
	const slots = Math.max(0, Math.floor(offset / (HOUR_PX / 2)))
	return Math.min(END_HOUR * 60, START_HOUR * 60 + slots * 30)
}

function onTimelineDragOver(event) {
	if (!dragging.value || locked.value) return
	dropHour.value = Math.floor(minuteAt(event) / 60)
}

function onTimelineDragLeave(event) {
	if (!event.currentTarget.contains(event.relatedTarget)) dropHour.value = null
}

function onTimelineDrop(event) {
	dropHour.value = null
	const payload = dragging.value
	dragging.value = null
	if (locked.value || !payload) return
	const startMin = minuteAt(event)
	if (payload.block) return moveBlock(payload.block, startMin, startMin + blockDuration(payload.block))
	scheduleItem(payload.item, startMin)
}

async function scheduleItem(item, startMin) {
	try {
		await call('ob_revops.api.my_day.schedule', {
			doctype: item.doctype,
			name: item.name,
			from_time: toISODateTime(atMinutes(date.value, startMin)),
			to_time: toISODateTime(atMinutes(date.value, startMin + item.minutes)),
		})
		toast.success(`Booked ${clockLabel(startMin)} · ${item.title}`)
	} catch (error) {
		toast.error(error.message)
	}
	reload()
}

async function moveBlock(record, startMin, endMin) {
	try {
		await call('ob_projects.api.blocks.move_block', {
			name: record.name,
			from_time: toISODateTime(atMinutes(date.value, startMin)),
			to_time: toISODateTime(atMinutes(date.value, endMin)),
		})
	} catch (error) {
		toast.error(error.message)
	}
	reload()
}

async function removeBlock(record) {
	try {
		await call('ob_projects.api.blocks.delete_block', { name: record.name })
		toast.success(`Off the timeline · ${record.subject || record.title}`)
	} catch (error) {
		toast.error(error.message)
	}
	reload()
}

async function splitAt(block) {
	// Split in the middle, to the nearest quarter hour: drag the second sitting
	// to when the work actually picked up again.
	const half = Math.min(Math.max(Math.round(block.minutes / 2 / 15) * 15, 15), block.minutes - 15)
	const at = new Date(block.start.getTime() + half * 60000)
	try {
		await call('ob_projects.api.blocks.split_block', { name: block.record.name, at_time: toISODateTime(at) })
		toast.success(`Split at ${formatTime(at)}`)
	} catch (error) {
		toast.error(error.message)
	}
	reload()
}

// Ticking a CRM task asks how it went and what comes next (tasks area).
const isWeek = computed(() => route.query.view === 'week')
const completing = reactive({ open: false, item: null, event: null, done: false })

function completeTask(item, event) {
	Object.assign(completing, { open: true, item, event, done: false })
}

function onCompleteClosed(isOpen) {
	if (isOpen) return
	// Cancelled: the card stays, so its box must not look ticked.
	if (!completing.done && completing.event?.target) completing.event.target.checked = false
	if (completing.done) reload()
}

function startResize(event, block) {
	resize.start(event, {
		id: block.record.name,
		startMin: minutesOfDay(block.start),
		endMin: minutesOfDay(block.end),
		item: block.record,
	})
}

function goTo(value) {
	router.replace({ query: { ...route.query, date: value || undefined } })
}

function shift(days) {
	const next = addDays(date.value, days)
	goTo(next === today.value ? null : next)
}

function tick() {
	today.value = todayISO()
	now.value = siteNow()
}

// ob_projects announces task and block changes, so its My Day and this one stay in step.
const { $socket } = globalStore()
const LIVE_EVENTS = ['ob_task_updated', 'ob_block_updated']
// Events are site-wide; a burst of them makes one refetch.
let liveTimer = null
const liveReload = () => {
	clearTimeout(liveTimer)
	liveTimer = setTimeout(reload, 500)
}

let timer = null
onMounted(() => {
	timer = setInterval(tick, 60 * 1000)
	window.addEventListener('focus', tick)
	for (const event of LIVE_EVENTS) $socket?.on(event, liveReload)
})
onUnmounted(() => {
	clearInterval(timer)
	window.removeEventListener('focus', tick)
	for (const event of LIVE_EVENTS) $socket?.off(event, liveReload)
	clearTimeout(liveTimer)
})

// Open the timeline scrolled to the working day (or to now).
watch(
	() => state.loaded,
	async (loaded) => {
		if (!loaded) return
		await nextTick()
		const anchor = nowTop.value ?? (9 - START_HOUR) * HOUR_PX
		timelineRef.value?.scrollTo({ top: Math.max(0, anchor - HOUR_PX) })
	},
)
</script>
