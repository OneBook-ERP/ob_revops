<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Demos</span>
					<span class="text-sm text-ink-gray-5">{{ subtitle }}</span>
				</div>
			</template>
			<template #right-header>
				<TabButtons v-model="view" :buttons="[{ label: 'Week', value: 'week' }, { label: 'List', value: 'list' }]" />
			</template>
		</LayoutHeader>

		<div class="flex flex-wrap items-center gap-2 px-3 py-3 sm:px-5">
			<template v-if="view === 'week'">
				<Button :icon="LucideChevronLeft" aria-label="Previous week" @click="shift(-7)" />
				<Button label="This week" @click="weekStart = mondayOf(new Date())" />
				<Button :icon="LucideChevronRight" aria-label="Next week" @click="shift(7)" />
				<span class="ml-1 text-base font-medium text-ink-gray-8">{{ weekLabel }}</span>
			</template>
			<TabButtons v-else v-model="bucket" :buttons="BUCKETS.map((b) => ({ label: b.label, value: b.value }))" />
			<div class="ml-auto w-56">
				<FormControl type="select" v-model="host" :options="hostOptions" aria-label="Host" />
			</div>
		</div>

		<p v-if="query.error" class="mx-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">{{ query.error.message }}</p>

		<div v-else-if="view === 'week'" class="grid min-h-0 flex-1 grid-cols-1 gap-2 overflow-y-auto px-3 pb-5 sm:grid-cols-7 sm:px-5">
			<section v-for="day in days" :key="day.key" class="flex min-w-0 flex-col gap-2 rounded-lg bg-surface-gray-1 p-2" :aria-label="day.label">
				<header class="flex items-baseline justify-between px-1">
					<span class="text-sm font-semibold" :class="day.today ? 'text-ink-blue-3' : 'text-ink-gray-7'">{{ day.label }}</span>
					<span class="text-xs text-ink-gray-5">{{ day.items.length || '' }}</span>
				</header>
				<button
					v-for="row in day.items"
					:key="row.name"
					class="rounded-md border border-outline-gray-1 bg-surface-white p-2 text-left shadow-sm hover:border-outline-gray-3"
					@click="open(row)"
				>
					<div class="flex items-center justify-between gap-1 text-sm">
						<span class="font-medium tabular-nums text-ink-gray-9">{{ time(row.starts_on) }}</span>
						<Badge v-if="row.status !== 'Booked'" :theme="STATUS_THEME[row.status]" :label="row.status" size="sm" />
					</div>
					<div class="mt-0.5 truncate text-sm text-ink-gray-8">{{ row.company || row.visitor_name }}</div>
					<div class="truncate text-xs text-ink-gray-5">{{ row.title }} · {{ firstName(row.host) }}</div>
				</button>
				<p v-if="!day.items.length" class="px-1 py-2 text-xs text-ink-gray-4">—</p>
			</section>
		</div>

		<div v-else class="min-h-0 flex-1 overflow-y-auto px-3 pb-5 sm:px-5">
			<p v-if="query.loaded && !rows.length" class="rounded-md border border-dashed border-outline-gray-2 px-3 py-6 text-center text-sm text-ink-gray-4">
				{{ BUCKETS.find((b) => b.value === bucket).empty }}
			</p>
			<table v-else class="w-full text-left text-base">
				<thead>
					<tr class="border-b border-outline-gray-2 text-sm text-ink-gray-5">
						<th class="py-2 pr-4 font-normal">When</th>
						<th class="py-2 pr-4 font-normal">Who</th>
						<th class="py-2 pr-4 font-normal">Meeting</th>
						<th class="py-2 pr-4 font-normal">Host</th>
						<th class="py-2 font-normal">Status</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="row in rows" :key="row.name" class="cursor-pointer border-b border-outline-gray-1 hover:bg-surface-gray-1" @click="open(row)">
						<td class="py-2.5 pr-4 tabular-nums">{{ dayAndTime(row.starts_on) }}</td>
						<td class="py-2.5 pr-4">
							<span class="block text-ink-gray-9">{{ row.company || row.visitor_name }}</span>
							<span class="block text-sm text-ink-gray-5">{{ row.visitor_name }} · {{ row.visitor_email }}</span>
						</td>
						<td class="py-2.5 pr-4">{{ row.title }}</td>
						<td class="py-2.5 pr-4">{{ fullName(row.host) }}</td>
						<td class="py-2.5"><Badge :theme="STATUS_THEME[row.status]" :label="row.status" /></td>
					</tr>
				</tbody>
			</table>
		</div>

		<Dialog v-model:open="detailOpen" :title="current ? `${current.title} · ${current.company || current.visitor_name}` : ''" size="lg">
			<template v-if="current">
				<dl class="grid grid-cols-[7rem_1fr] gap-x-3 gap-y-2 text-base">
					<dt class="text-ink-gray-5">When</dt>
					<dd>{{ dayAndTime(current.starts_on) }} – {{ time(current.ends_on) }}</dd>
					<dt class="text-ink-gray-5">Visitor</dt>
					<dd>{{ current.visitor_name }} · {{ current.visitor_email }}<span v-if="current.visitor_mobile"> · {{ current.visitor_mobile }}</span></dd>
					<dt class="text-ink-gray-5">Joining</dt>
					<dd>{{ current.attendees.map((a) => fullName(a.user) + (a.role === 'Host' ? ' (host)' : '')).join(', ') }}</dd>
					<template v-for="(label, key) in ANSWERS" :key="key">
						<template v-if="current.answers?.[key]">
							<dt class="text-ink-gray-5">{{ label }}</dt>
							<dd>{{ current.answers[key] }}</dd>
						</template>
					</template>
					<dt class="text-ink-gray-5">Status</dt>
					<dd><Badge :theme="STATUS_THEME[current.status]" :label="current.status" /></dd>
				</dl>
				<div class="mt-4 flex flex-wrap gap-2">
					<Button label="Open lead" @click="router.push(current.route.replace('/crm', ''))" />
					<Button v-if="current.meet_link" label="Join Meet" @click="window.open(current.meet_link, '_blank')" />
					<template v-if="live">
						<Button v-if="current.past" theme="green" label="Held" :loading="busy === 'held'" @click="act('held')" />
						<Button v-if="current.past" label="No-show" :loading="busy === 'no_show'" @click="act('no_show')" />
					</template>
					<Button v-if="current.status === 'No-show'" label="Send reschedule link" :loading="busy === 'send_reschedule_link'" @click="act('send_reschedule_link', {}, 'Reschedule link sent')" />
				</div>
				<div v-if="live" class="mt-5 flex flex-col gap-3 border-t border-outline-gray-1 pt-4">
					<div class="flex flex-wrap items-end gap-2">
						<FormControl type="datetime-local" label="Move to" v-model="moveTo" />
						<Button label="Reschedule" :disabled="!moveTo" :loading="busy === 'reschedule'" @click="act('reschedule', { start: moveTo.replace('T', ' ') + ':00' }, 'Rescheduled; the visitor is told')" />
					</div>
					<div class="flex flex-wrap items-end gap-2">
						<div class="w-60"><FormControl type="select" label="Add someone" :options="addOptions" v-model="addUser" /></div>
						<Button label="Add" :disabled="!addUser" :loading="busy === 'add_person'" @click="act('add_person', { user: addUser }, 'Added and invited')" />
					</div>
					<div class="flex flex-wrap items-end gap-2">
						<div class="w-72"><FormControl label="Cancel reason (optional)" v-model="reason" /></div>
						<Button theme="red" label="Cancel meeting" :loading="busy === 'cancel'" @click="act('cancel', { reason }, 'Cancelled; the visitor is told')" />
					</div>
				</div>
				<p v-if="actError" class="mt-3 text-sm text-ink-red-4" role="alert">{{ actError }}</p>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Badge, Button, Dialog, FormControl, TabButtons, toast } from 'frappe-ui'
import LucideChevronLeft from '~icons/lucide/chevron-left'
import LucideChevronRight from '~icons/lucide/chevron-right'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'

const BUCKETS = [
	{ label: 'Upcoming', value: 'upcoming', empty: 'Nothing booked ahead.' },
	{ label: 'Today', value: 'today', empty: 'No meetings today.' },
	{ label: 'Past', value: 'past', empty: 'No past meetings.' },
	{ label: 'Cancelled', value: 'cancelled', empty: 'Nothing cancelled.' },
]
// What the visitor told us on the booking page.
const ANSWERS = { staff_size: 'Team size', current_system: 'Uses today', notes: 'Wants us to prepare' }
const STATUS_THEME = { Booked: 'blue', Rescheduled: 'orange', Held: 'green', 'No-show': 'red', Cancelled: 'gray' }

const router = useRouter()
const window = globalThis
const view = ref('week')
const bucket = ref('upcoming')
const host = ref('')
const weekStart = ref(mondayOf(new Date()))

const people = useQuery('ob_revops.sales.demos.get_meeting_types', () => ({}))
const users = computed(() => people.data?.users || [])
const fullName = (user) => users.value.find((u) => u.name === user)?.full_name || user
const firstName = (user) => fullName(user).split(' ')[0]
const hostOptions = computed(() => [{ label: 'Everyone', value: '' }, ...users.value.map((u) => ({ label: u.full_name || u.name, value: u.name }))])
const addOptions = computed(() => [
	{ label: '', value: '' },
	...users.value.filter((u) => !current.value?.attendees.some((a) => a.user === u.name)).map((u) => ({ label: u.full_name || u.name, value: u.name })),
])

const query = useQuery('ob_revops.sales.demos.get_bookings', () =>
	view.value === 'week'
		? { start: iso(weekStart.value), end: iso(addDays(weekStart.value, 6)), host: host.value, view: 'week' }
		: { view: 'list', bucket: bucket.value, host: host.value },
)
const rows = computed(() => query.data || [])

const days = computed(() =>
	Array.from({ length: 7 }, (_, i) => {
		const day = addDays(weekStart.value, i)
		const key = iso(day)
		return {
			key,
			today: key === iso(new Date()),
			label: day.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' }),
			items: rows.value.filter((row) => row.starts_on.slice(0, 10) === key),
		}
	}),
)
const weekLabel = computed(() => `${days.value[0].label} – ${days.value[6].label}`)
const subtitle = computed(() => (view.value === 'week' ? `${rows.value.length} this week` : `${rows.value.length} ${bucket.value}`))

function mondayOf(date) {
	const d = new Date(date.getFullYear(), date.getMonth(), date.getDate())
	d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
	return d
}
function addDays(date, n) {
	const d = new Date(date)
	d.setDate(d.getDate() + n)
	return d
}
function iso(date) {
	return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
function shift(n) {
	weekStart.value = addDays(weekStart.value, n)
}
// Times are the site's own (as stored); shown as written, not converted.
const time = (value) => String(value).slice(11, 16)
const dayAndTime = (value) =>
	`${new Date(String(value).slice(0, 10) + 'T00:00').toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })}, ${time(value)}`

const detailOpen = ref(false)
const current = ref(null)
const live = computed(() => current.value && ['Booked', 'Rescheduled'].includes(current.value.status))
const moveTo = ref('')
const addUser = ref('')
const reason = ref('')
const busy = ref('')
const actError = ref('')

function open(row) {
	current.value = row
	moveTo.value = ''
	addUser.value = ''
	reason.value = ''
	actError.value = ''
	detailOpen.value = true
}

async function act(action, args = {}, message = 'Saved') {
	busy.value = action
	actError.value = ''
	try {
		await call('ob_revops.sales.demos.act', { name: current.value.name, action, ...args })
		toast.success(message)
		detailOpen.value = false
		query.reload()
	} catch (error) {
		actError.value = error.message
	} finally {
		busy.value = ''
	}
}
</script>
