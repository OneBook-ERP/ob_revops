<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<PageTabs :tabs="MARKETING_TABS" label="Marketing" />
					<span v-if="tab === 'Calendar'" class="text-sm text-ink-gray-5">{{ monthLabel }}</span>
				</div>
			</template>
			<template #right-header>
				<template v-if="tab === 'Calendar'">
					<Button variant="ghost" label="‹" aria-label="Previous month" @click="shift(-1)" />
					<Button label="This month" @click="month = thisMonth()" />
					<Button variant="ghost" label="›" aria-label="Next month" @click="shift(1)" />
				</template>
				<div class="flex gap-1" role="tablist" aria-label="Section">
					<Button v-for="t in TABS" :key="t" role="tab" :aria-selected="tab === t" :variant="tab === t ? 'subtle' : 'ghost'" :label="t" @click="tab = t" />
				</div>
				<Button variant="solid" label="New piece" @click="edit(null)" />
			</template>
		</LayoutHeader>

		<div v-if="tab === 'Calendar'" class="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_18rem]">
			<div class="min-h-0 overflow-auto p-4">
				<p v-if="cal.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ cal.error.message }}</p>
				<div class="grid min-w-[42rem] grid-cols-7 gap-px overflow-hidden rounded-lg border border-outline-gray-2 bg-outline-gray-2">
					<div v-for="d in WEEKDAYS" :key="d" class="bg-surface-gray-1 px-2 py-1 text-xs font-medium text-ink-gray-5">{{ d }}</div>
					<div
						v-for="cell in cells"
						:key="cell.key"
						:class="['min-h-[6.5rem] p-1.5', cell.inMonth ? 'bg-surface-white' : 'bg-surface-gray-1', dropDay === cell.date && 'ring-2 ring-inset ring-outline-gray-4']"
						@dragover.prevent="cell.inMonth && (dropDay = cell.date)"
						@dragleave="dropDay = null"
						@drop.prevent="dropOn(cell.date)"
					>
						<div :class="['text-xs tabular-nums', cell.date === today ? 'font-semibold text-ink-gray-9' : 'text-ink-gray-5']">{{ cell.day }}</div>
						<button
							v-for="piece in cell.pieces"
							:key="piece.name"
							draggable="true"
							:class="['mt-1 block w-full truncate rounded px-1.5 py-0.5 text-left text-xs', CHANNEL_CLASS[piece.content_channel] || 'bg-surface-gray-2 text-ink-gray-8', piece.status === 'Completed' && 'line-through opacity-70']"
							:title="`${piece.content_channel}: ${piece.subject}`"
							@dragstart="dragging = piece"
							@click="edit(piece)"
						>
							{{ piece.subject }}
						</button>
					</div>
				</div>
			</div>
			<aside class="border-t border-outline-gray-2 p-4 lg:border-l lg:border-t-0" aria-labelledby="unscheduled-heading" @dragover.prevent @drop.prevent="dropOn(null)">
				<h2 id="unscheduled-heading" class="mb-1 text-base font-semibold text-ink-gray-8">Not scheduled</h2>
				<p class="mb-3 text-sm text-ink-gray-5">Drag onto a day to schedule.</p>
				<p v-if="cal.data && !cal.data.unscheduled.length" class="text-sm text-ink-gray-4">Nothing waiting.</p>
				<ul class="flex flex-col gap-1.5">
					<li v-for="piece in cal.data?.unscheduled || []" :key="piece.name">
						<button draggable="true" class="w-full rounded border border-outline-gray-2 px-2 py-1.5 text-left text-sm hover:bg-surface-gray-1" @dragstart="dragging = piece" @click="edit(piece)">
							<span class="text-ink-gray-5">{{ piece.content_channel }} · </span>{{ piece.subject }}
						</button>
					</li>
				</ul>
				<p v-if="moveError" class="mt-3 text-sm text-ink-red-4">{{ moveError }}</p>
			</aside>
		</div>

		<div v-else class="min-h-0 flex-1 overflow-auto p-5">
			<p class="mb-4 max-w-3xl text-base text-ink-gray-6">
				Leads are credited to a piece when they arrive with its UTM content tag (give each piece's links <code>utm_content=&lt;tag&gt;</code>). What people say
				themselves sits beside it — UTMs miss word of mouth.
			</p>
			<p v-if="credit.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ credit.error.message }}</p>
			<template v-else-if="credit.data">
				<h2 class="mb-2 text-base font-semibold text-ink-gray-8">By piece</h2>
				<p v-if="!credit.data.pieces.length" class="text-sm text-ink-gray-5">No piece has a UTM content tag yet.</p>
				<SimpleTable v-else :columns="PIECE_COLUMNS" :rows="credit.data.pieces" row-key="name" />
				<div class="mt-6 grid gap-6 lg:grid-cols-2">
					<section>
						<h2 class="mb-2 text-base font-semibold text-ink-gray-8">Self-reported ("how did you hear")</h2>
						<p v-if="!credit.data.self_reported.length" class="text-sm text-ink-gray-5">No answers yet.</p>
						<SimpleTable v-else :columns="SELF_COLUMNS" :rows="credit.data.self_reported" row-key="answer" />
					</section>
					<section>
						<h2 class="mb-2 text-base font-semibold text-ink-gray-8">Tags with no piece</h2>
						<p v-if="!credit.data.untagged.length" class="text-sm text-ink-gray-5">Every tag matches a piece.</p>
						<SimpleTable v-else :columns="UNTAGGED_COLUMNS" :rows="credit.data.untagged" row-key="tag" />
					</section>
				</div>
			</template>
		</div>

		<Dialog v-model:open="editOpen" :title="draft.name ? 'Edit piece' : 'New piece'" size="xl">
			<div class="grid gap-4 sm:grid-cols-2">
				<FormControl class="sm:col-span-2" label="Title" v-model="draft.subject" required />
				<FormControl type="select" label="Channel" :options="CHANNELS" v-model="draft.content_channel" />
				<FormControl type="date" label="Publish date" v-model="draft.publish_date" />
				<FormControl label="UTM content tag" v-model="draft.content_utm" placeholder="yt-erpnext-manufacturing" description="Use it as utm_content in the piece's links." />
				<FormControl label="Published URL" type="url" v-model="draft.content_url" />
				<FormControl class="sm:col-span-2" type="select" label="Campaign" :options="campaignOptions" v-model="draft.context_record" />
			</div>
			<p v-if="saveError" class="mt-3 text-sm text-ink-red-4" role="alert">{{ saveError }}</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button label="Cancel" @click="editOpen = false" />
					<Button variant="solid" label="Save" :loading="saving" @click="save" />
				</div>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Button, Dialog, FormControl } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import PageTabs from '../components/PageTabs.vue'
import { MARKETING_TABS } from '../components/tabs'
import { call } from '../api'
import { useQuery } from '../useQuery'
import SimpleTable from './SimpleTable.vue'
import { date, number, options } from './format'

const TABS = ['Calendar', 'Leads by content']
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const CHANNELS = ['Blog', 'YouTube', 'Instagram', 'LinkedIn', 'Newsletter', 'Webinar', 'Other']
const CHANNEL_CLASS = {
	Blog: 'bg-surface-blue-2 text-ink-blue-3',
	YouTube: 'bg-surface-red-2 text-ink-red-4',
	Instagram: 'bg-surface-pink-2 text-ink-pink-3',
	LinkedIn: 'bg-surface-cyan-2 text-ink-cyan-3',
	Newsletter: 'bg-surface-amber-2 text-ink-amber-3',
	Webinar: 'bg-surface-violet-2 text-ink-violet-3',
}
const PIECE_COLUMNS = [
	{ key: 'subject', label: 'Piece' },
	{ key: 'content_channel', label: 'Channel' },
	{ key: 'publish_date', label: 'Published', format: date },
	{ key: 'content_utm', label: 'Tag' },
	{ key: 'leads', label: 'Leads', format: number, num: true },
	{ key: 'mqls', label: 'MQLs', format: number, num: true },
	{ key: 'deals', label: 'Deals', format: number, num: true },
]
const SELF_COLUMNS = [
	{ key: 'answer', label: 'Answer' },
	{ key: 'leads', label: 'Leads', format: number, num: true },
	{ key: 'mqls', label: 'MQLs', format: number, num: true },
]
const UNTAGGED_COLUMNS = [
	{ key: 'tag', label: 'utm_content' },
	{ key: 'leads', label: 'Leads', format: number, num: true },
]

const pad = (n) => String(n).padStart(2, '0')
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const thisMonth = () => iso(new Date()).slice(0, 7)
const today = iso(new Date())

const tab = ref('Calendar')
const month = ref(thisMonth())
const cal = useQuery('ob_revops.marketing.content.get_calendar', () => ({ month: month.value }))
const credit = useQuery('ob_revops.marketing.content.content_leads', () => ({}))
const opts = useQuery('ob_revops.marketing.campaigns.get_options', () => ({}))
const campaignOptions = computed(() => options(opts.data?.campaigns, 'No campaign'))

const monthLabel = computed(() => new Date(`${month.value}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' }))

function shift(step) {
	const d = new Date(`${month.value}-01T00:00:00`)
	d.setMonth(d.getMonth() + step)
	month.value = iso(d).slice(0, 7)
}

const cells = computed(() => {
	const first = new Date(`${month.value}-01T00:00:00`)
	const start = new Date(first)
	start.setDate(1 - ((first.getDay() + 6) % 7))
	const byDay = {}
	for (const piece of cal.data?.scheduled || []) (byDay[piece.publish_date] ||= []).push(piece)
	return Array.from({ length: 42 }, (_, i) => {
		const d = new Date(start)
		d.setDate(start.getDate() + i)
		const key = iso(d)
		return { key, date: key, day: d.getDate(), inMonth: key.slice(0, 7) === month.value, pieces: byDay[key] || [] }
	})
})

// drag to (re)schedule
const dragging = ref(null)
const dropDay = ref(null)
const moveError = ref('')

async function dropOn(day) {
	dropDay.value = null
	const piece = dragging.value
	dragging.value = null
	if (!piece || (piece.publish_date || null) === day) return
	moveError.value = ''
	try {
		await call('ob_revops.marketing.content.save_content', { name: piece.name, values: { publish_date: day } })
		cal.reload()
	} catch (e) {
		moveError.value = e.message
	}
}

// edit
const editOpen = ref(false)
const draft = ref({})
const saving = ref(false)
const saveError = ref('')

function edit(piece) {
	draft.value = piece
		? { name: piece.name, subject: piece.subject, content_channel: piece.content_channel, publish_date: piece.publish_date || '', content_utm: piece.content_utm || '', content_url: piece.content_url || '', context_record: piece.context_record || '' }
		: { subject: '', content_channel: 'YouTube', publish_date: '', content_utm: '', content_url: '', context_record: '' }
	saveError.value = ''
	editOpen.value = true
}

async function save() {
	saving.value = true
	saveError.value = ''
	const { name, ...values } = draft.value
	try {
		await call('ob_revops.marketing.content.save_content', { name: name || null, values })
		editOpen.value = false
		cal.reload()
		credit.reload()
	} catch (e) {
		saveError.value = e.message
	} finally {
		saving.value = false
	}
}
</script>
