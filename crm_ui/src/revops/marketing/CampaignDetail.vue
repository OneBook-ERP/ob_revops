<template>
	<div class="min-h-0 flex-1 overflow-auto p-5">
		<p v-if="state.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ state.error.message }}</p>
		<template v-else-if="data">
			<dl class="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
				<div v-for="tile in tiles" :key="tile.label" class="rounded-lg border border-outline-gray-2 p-3">
					<dt class="text-sm text-ink-gray-5">{{ tile.label }}</dt>
					<dd class="mt-1 text-xl font-semibold tabular-nums text-ink-gray-9">{{ tile.value }}</dd>
				</div>
			</dl>

			<div class="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
				<section aria-labelledby="campaign-setup" class="rounded-lg border border-outline-gray-2 p-4">
					<div class="mb-4 flex items-center justify-between">
						<h2 id="campaign-setup" class="text-base font-semibold text-ink-gray-8">Setup</h2>
						<div class="flex items-center gap-2">
							<span v-if="saved" class="text-sm text-ink-green-3">Saved</span>
							<Button variant="solid" label="Save" :loading="saving" :disabled="!dirty" @click="save" />
						</div>
					</div>
					<CampaignForm v-model="form" :options="options" />
					<p v-if="saveError" class="mt-3 text-sm text-ink-red-4">{{ saveError }}</p>
					<div v-if="form.landing_page" class="mt-4 rounded-md bg-surface-gray-1 p-3">
						<p class="text-sm font-medium text-ink-gray-7">Tracked link for this campaign</p>
						<p class="mt-1 break-all font-mono text-sm text-ink-gray-8">{{ trackedLink }}</p>
						<p class="mt-1 text-xs text-ink-gray-5">Leads arriving through it are filed under this campaign by the onebook.app snippet.</p>
					</div>
				</section>

				<section aria-labelledby="campaign-plan" class="rounded-lg border border-outline-gray-2 p-4">
					<h2 id="campaign-plan" class="mb-4 text-base font-semibold text-ink-gray-8">Plan, targets and pacing</h2>
					<CampaignPlanPanel :campaign="name" @saved="reload" />
				</section>
			</div>

			<section aria-labelledby="campaign-spend" class="mt-6">
				<h2 id="campaign-spend" class="mb-2 text-base font-semibold text-ink-gray-8">Spend by platform</h2>
				<p v-if="data.spend === null" class="text-sm text-ink-gray-5">Spend is visible to marketing and sales managers.</p>
				<p v-else-if="!data.spend.length" class="text-sm text-ink-gray-5">No spend recorded. Import a CSV or connect the platform under Ad & Organic Data.</p>
				<SimpleTable v-else :columns="SPEND_COLUMNS" :rows="data.spend" row-key="platform" />
			</section>

			<section aria-labelledby="campaign-leads" class="mt-6">
				<h2 id="campaign-leads" class="mb-2 text-base font-semibold text-ink-gray-8">Leads <span class="text-sm font-normal text-ink-gray-5">{{ data.totals.leads > data.leads.length ? `latest ${data.leads.length} of ${data.totals.leads}` : '' }}</span></h2>
				<p v-if="!data.leads.length" class="text-sm text-ink-gray-5">No leads yet.</p>
				<SimpleTable v-else :columns="LEAD_COLUMNS" :rows="data.leads" row-key="name" :link="(row) => ({ name: 'Lead', params: { leadId: row.name } })" />
			</section>

			<section aria-labelledby="campaign-deals" class="mt-6">
				<h2 id="campaign-deals" class="mb-2 text-base font-semibold text-ink-gray-8">Deals</h2>
				<p v-if="!data.deals.length" class="text-sm text-ink-gray-5">No deals yet.</p>
				<SimpleTable v-else :columns="DEAL_COLUMNS" :rows="data.deals" row-key="name" :link="(row) => ({ name: 'Deal', params: { dealId: row.name } })" />
			</section>

			<section aria-labelledby="campaign-tasks" class="mt-6">
				<div class="mb-2 flex items-center gap-3">
					<h2 id="campaign-tasks" class="text-base font-semibold text-ink-gray-8">Tasks</h2>
					<Button label="Add task" @click="taskOpen = true" />
					<a href="/ob-projects" class="text-sm text-ink-gray-5 underline hover:text-ink-gray-8">Open the board in Projects</a>
				</div>
				<p v-if="!data.tasks.length" class="text-sm text-ink-gray-5">No tasks linked to this campaign.</p>
				<SimpleTable v-else :columns="TASK_COLUMNS" :rows="data.tasks" row-key="name" />
			</section>
			<NewMarketingTaskDialog v-model:open="taskOpen" :options="taskOptions.data" :campaign="name" @created="state.reload()" />
		</template>
	</div>
</template>

<script setup>
// Props: name — UTM Campaign; options — campaigns.get_options. Emits changed after a save.
import { computed, ref, watch } from 'vue'
import { Button } from 'frappe-ui'
import CampaignPlanPanel from '@/revops/cycle/CampaignPlanPanel.vue'
import NewMarketingTaskDialog from '@/revops/tasks/NewMarketingTaskDialog.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'
import CampaignForm from './CampaignForm.vue'
import SimpleTable from './SimpleTable.vue'
import { date, money, number } from './format'

const props = defineProps({ name: { type: String, required: true }, options: { type: Object, default: null } })
const emit = defineEmits(['changed'])

const FIELDS = ['campaign_status', 'channel', 'campaign_owner', 'offer', 'landing_page', 'start_date', 'end_date']
const SPEND_COLUMNS = [
	{ key: 'platform', label: 'Platform' },
	{ key: 'spend_inr', label: 'Spend', format: money, num: true },
	{ key: 'impressions', label: 'Impressions', format: number, num: true },
	{ key: 'clicks', label: 'Clicks', format: number, num: true },
	{ key: 'platform_leads', label: 'Platform leads', format: number, num: true },
	{ key: 'first_day', label: 'From', format: date },
	{ key: 'last_day', label: 'To', format: date },
]
const LEAD_COLUMNS = [
	{ key: 'lead_name', label: 'Lead' },
	{ key: 'organization', label: 'Organisation' },
	{ key: 'status', label: 'Stage' },
	{ key: 'icp_fit', label: 'Fit' },
	{ key: 'lead_temperature', label: 'Intent' },
	{ key: 'mql', label: 'MQL', format: (v) => (v ? 'Yes' : '') },
	{ key: 'source', label: 'Channel' },
	{ key: 'creation', label: 'Created', format: date },
]
const DEAL_COLUMNS = [
	{ key: 'organization', label: 'Organisation' },
	{ key: 'status', label: 'Stage' },
	{ key: 'deal_value', label: 'First-year value', format: money, num: true },
	{ key: 'deal_owner', label: 'Owner' },
	{ key: 'creation', label: 'Created', format: date },
]
const TASK_COLUMNS = [
	{ key: 'subject', label: 'Task' },
	{ key: 'status', label: 'Status' },
	{ key: 'exp_end_date', label: 'Due', format: date },
	{ key: 'project', label: 'Project' },
]

const state = useQuery('ob_revops.marketing.campaigns.get_campaign', () => ({ name: props.name }))
const data = computed(() => state.data)
const taskOpen = ref(false)
const taskOptions = useQuery('ob_revops.tasks.marketing.get_task_options', () => ({}))
const form = ref({})
const saving = ref(false)
const saved = ref(false)
const saveError = ref('')

watch(
	() => state.data,
	(value) => {
		if (value) form.value = Object.fromEntries(FIELDS.map((f) => [f, value.campaign[f] || '']))
	},
	{ immediate: true },
)

const dirty = computed(() => !!data.value && FIELDS.some((f) => (form.value[f] || '') !== (data.value.campaign[f] || '')))

const tiles = computed(() => {
	const t = data.value.totals
	return [
		{ label: 'Leads', value: number(t.leads) },
		{ label: 'MQLs', value: number(t.mqls) },
		{ label: 'Deals', value: number(t.deals) },
		{ label: 'Won', value: number(t.won) },
		{ label: 'Spend', value: money(t.spend_inr) },
		{ label: 'Cost per lead', value: money(t.cpl) },
		{ label: 'Cost per MQL', value: money(t.cost_per_mql) },
	]
})

const trackedLink = computed(() => {
	const c = data.value?.campaign
	if (!c || !form.value.landing_page) return ''
	try {
		const url = new URL(form.value.landing_page)
		url.searchParams.set('utm_campaign', c.slug || c.name)
		return url.toString()
	} catch {
		return form.value.landing_page
	}
})

function reload() {
	state.reload()
	emit('changed')
}

async function save() {
	saving.value = true
	saved.value = false
	saveError.value = ''
	try {
		await call('ob_revops.marketing.campaigns.save_campaign', { name: props.name, values: form.value })
		saved.value = true
		reload()
	} catch (error) {
		saveError.value = error.message
	} finally {
		saving.value = false
	}
}
</script>
