<template>
	<div class="flex h-full flex-col overflow-hidden">
		<PageHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Meeting Types</span>
					<span class="text-sm text-ink-gray-5">What visitors can book on the website and from shared links</span>
				</div>
			</template>
			<template #right-header>
				<Button v-if="data?.can_edit" variant="solid" label="New meeting type" :iconLeft="LucidePlus" @click="edit(null)" />
			</template>
		</PageHeader>

		<div class="min-h-0 flex-1 overflow-y-auto p-5 sm:px-8">
			<p v-if="query.error" class="rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
				{{ query.error.message }}
			</p>
			<p v-else-if="query.loaded && !types.length" class="rounded-md border border-dashed border-outline-gray-2 px-3 py-6 text-center text-sm text-ink-gray-4">
				No meeting types yet.
			</p>
			<ul class="flex max-w-4xl flex-col gap-3">
				<li v-for="row in types" :key="row.name" class="rounded-lg border border-outline-gray-2 bg-surface-white p-4">
					<div class="flex flex-wrap items-start justify-between gap-3">
						<div class="min-w-0">
							<div class="flex items-center gap-2">
								<span class="text-base font-semibold text-ink-gray-9">{{ row.title }}</span>
								<Badge v-if="!row.active" theme="gray" label="Off" />
								<Badge v-else-if="!row.is_open" theme="orange" label="No hosts yet" />
								<Badge v-else theme="green" label="Taking bookings" />
							</div>
							<div class="mt-1 text-sm text-ink-gray-5">
								{{ row.minutes }} min · {{ row.location }} · {{ row.host_mode }}
								<template v-if="row.hosts.length"> · {{ names(row.hosts) }}</template>
							</div>
							<a :href="row.link" target="_blank" rel="noopener" class="mt-1 block truncate text-sm text-ink-blue-3 hover:underline">{{ row.link }}</a>
						</div>
						<div class="flex flex-wrap gap-2">
							<Dropdown :options="shareOptions(row)">
								<Button label="Copy link" :iconRight="LucideChevronDown" />
							</Dropdown>
							<Button label="Embed code" @click="copyEmbed(row)" />
							<Button v-if="data?.can_edit" label="Edit" @click="edit(row)" />
						</div>
					</div>
				</li>
			</ul>
		</div>

		<Dialog v-model:open="editorOpen" :title="draft.name ? `Edit ${draft.title}` : 'New meeting type'" size="3xl">
			<div class="flex flex-col gap-6">
				<section class="grid gap-3 sm:grid-cols-3">
					<FormControl class="sm:col-span-2" label="Title" v-model="draft.title" placeholder="Free Process Audit" />
					<FormControl label="Address (slug)" v-model="draft.slug" placeholder="free-process-audit" :description="`/book/${draft.slug || '…'}`" />
					<FormControl type="number" label="Length (minutes)" v-model="draft.minutes" />
					<FormControl type="number" label="Buffer after (minutes)" v-model="draft.buffer_minutes" />
					<FormControl type="select" label="Offer recorded on the lead" :options="['', ...(data?.offers || [])]" v-model="draft.offer" />
					<FormControl type="checkbox" label="Taking bookings" v-model="draft.active" />
				</section>

				<section class="flex flex-col gap-3">
					<h3 class="text-sm font-semibold text-ink-gray-7">Hosts</h3>
					<FormControl type="select" label="Who takes it" :options="HOST_MODES" v-model="draft.host_mode" :description="MODE_HELP[draft.host_mode]" />
					<PeopleList v-model="draft.hosts" :users="data?.users || []" :ordered="draft.host_mode === 'Group'" :max="draft.host_mode === 'One person' ? 1 : 0" add-label="Add host" />
					<h3 class="mt-2 text-sm font-semibold text-ink-gray-7">Also invite</h3>
					<p class="-mt-2 text-sm text-ink-gray-5">Added to every booking. Their calendars don't limit the times offered.</p>
					<PeopleList v-model="draft.also_invite" :users="data?.users || []" add-label="Add person" />
				</section>

				<section class="grid gap-3 sm:grid-cols-3">
					<h3 class="text-sm font-semibold text-ink-gray-7 sm:col-span-3">Availability</h3>
					<FormControl type="number" label="Minimum notice (hours)" v-model="draft.min_notice_hours" />
					<FormControl type="number" label="Bookable days ahead" v-model="draft.days_ahead" />
					<FormControl type="number" label="Max per host per day" v-model="draft.max_per_host_per_day" />
					<p class="text-sm text-ink-gray-5 sm:col-span-3">Each host's working hours are set on Team Setup; holidays, leave, My Day and Google Calendar take time away.</p>
				</section>

				<section class="grid gap-3 sm:grid-cols-3">
					<h3 class="text-sm font-semibold text-ink-gray-7 sm:col-span-3">Location and questions</h3>
					<FormControl type="select" label="Where" :options="LOCATIONS" v-model="draft.location" />
					<FormControl
						v-if="draft.location === 'Office' || draft.location === 'Fixed link'"
						class="sm:col-span-2"
						:label="draft.location === 'Office' ? 'Address' : 'Meeting link'"
						v-model="draft.location_detail"
					/>
					<div class="flex flex-wrap gap-4 sm:col-span-3">
						<FormControl type="checkbox" label="Ask team size" v-model="draft.ask_staff_size" />
						<FormControl type="checkbox" label="Ask current system" v-model="draft.ask_current_system" />
						<FormControl type="checkbox" label="Ask what to prepare" v-model="draft.ask_notes" />
					</div>
				</section>

				<section class="grid gap-3">
					<h3 class="text-sm font-semibold text-ink-gray-7">Page text</h3>
					<FormControl label="Headline" v-model="draft.headline" placeholder="Your ERP, built and run by one team" />
					<FormControl type="textarea" label="Pitch" v-model="draft.pitch" />
					<FormControl type="textarea" label="Bullets (one per line)" v-model="draft.bullets" />
					<FormControl label="Testimonial line" v-model="draft.testimonial" />
				</section>

				<section class="grid gap-3 sm:grid-cols-3">
					<h3 class="text-sm font-semibold text-ink-gray-7 sm:col-span-3">Reminders and embedding</h3>
					<FormControl type="checkbox" label="Remind the visitor 24 h before" v-model="draft.remind_visitor_24h" />
					<FormControl type="checkbox" label="Remind the visitor 1 h before" v-model="draft.remind_visitor_1h" />
					<FormControl type="checkbox" label="Alert hosts 15 min before" v-model="draft.remind_host_15m" />
					<FormControl class="sm:col-span-3" type="textarea" label="Sites allowed to embed the page (one per line)" v-model="draft.embed_domains" placeholder="https://onebook.app" />
				</section>
			</div>
			<p v-if="saveError" class="mt-3 text-sm text-ink-red-4" role="alert">{{ saveError }}</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button label="Cancel" @click="editorOpen = false" />
					<Button variant="solid" label="Save" :loading="saving" @click="save" />
				</div>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Badge, Button, Dialog, Dropdown, FormControl, toast } from 'frappe-ui'
import LucideChevronDown from '~icons/lucide/chevron-down'
import LucidePlus from '~icons/lucide/plus'
import PageHeader from '../components/PageHeader.vue'
import { call, get } from '../api'
import { useQuery } from '../useQuery'
import PeopleList from './PeopleList.vue'

const HOST_MODES = ['Round robin', 'Group', 'One person']
const MODE_HELP = {
	'Round robin': 'Whoever is free and has had the fewest of these lately. The lead owner presents when free.',
	Group: 'The first free host, in the order below. The lead owner presents when free.',
	'One person': 'Always the one host below.',
}
const LOCATIONS = ['Google Meet', 'Phone', 'Office', 'Fixed link']
const SHARE = [
	['Website', null],
	['LinkedIn post', 'utm_source=linkedin&utm_medium=social'],
	['Instagram', 'utm_source=instagram&utm_medium=social'],
	['YouTube', 'utm_source=youtube&utm_medium=social'],
	['WhatsApp', 'utm_source=whatsapp&utm_medium=social'],
	['Email', 'utm_source=email&utm_medium=email'],
]
const BLANK = {
	title: '',
	slug: '',
	active: 1,
	minutes: 30,
	buffer_minutes: 15,
	offer: '',
	host_mode: 'Round robin',
	hosts: [],
	also_invite: [],
	min_notice_hours: 12,
	days_ahead: 14,
	max_per_host_per_day: 4,
	location: 'Google Meet',
	location_detail: '',
	ask_staff_size: 1,
	ask_current_system: 1,
	ask_notes: 1,
	headline: '',
	pitch: '',
	bullets: '',
	testimonial: '',
	remind_visitor_24h: 1,
	remind_visitor_1h: 1,
	remind_host_15m: 1,
	embed_domains: 'https://onebook.app',
}

const query = useQuery('ob_revops.sales.demos.get_meeting_types', () => ({}))
const data = computed(() => query.data)
const types = computed(() => data.value?.types || [])
const fullNames = computed(() => Object.fromEntries((data.value?.users || []).map((u) => [u.name, u.full_name || u.name])))
const names = (users) => users.map((u) => fullNames.value[u] || u).join(', ')

function shareOptions(row) {
	return SHARE.map(([label, utm]) => ({
		label,
		onClick: () => copy(utm ? `${row.link}?${utm}&utm_campaign=${row.slug}` : row.link, `${label} link copied`),
	}))
}

async function copyEmbed(row) {
	copy(await get('ob_revops.sales.demos.embed_snippet', { name: row.name }), 'Embed code copied')
}

async function copy(text, message) {
	try {
		await navigator.clipboard.writeText(text)
		toast.success(message)
	} catch {
		toast.error('Copy failed; your browser blocked the clipboard.')
	}
}

const editorOpen = ref(false)
const draft = ref({ ...BLANK })
const saving = ref(false)
const saveError = ref('')

function edit(row) {
	draft.value = row ? JSON.parse(JSON.stringify(row)) : { ...BLANK, hosts: [], also_invite: [] }
	saveError.value = ''
	editorOpen.value = true
}

async function save() {
	saving.value = true
	saveError.value = ''
	try {
		const { name, is_open, link, ...values } = draft.value
		await call('ob_revops.sales.demos.save_meeting_type', { values, name: name || null })
		editorOpen.value = false
		toast.success('Meeting type saved')
		query.reload()
	} catch (error) {
		saveError.value = error.message
	} finally {
		saving.value = false
	}
}
</script>
