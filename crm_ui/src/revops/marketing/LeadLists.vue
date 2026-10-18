<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<PageTabs :tabs="MARKETING_TABS" label="Marketing" />
			</template>
			<template #right-header>
				<div class="flex gap-1" role="tablist" aria-label="Section">
					<Button v-for="t in TABS" :key="t" role="tab" :aria-selected="tab === t" :variant="tab === t ? 'subtle' : 'ghost'" :label="t" @click="tab = t" />
				</div>
			</template>
		</LayoutHeader>

		<div class="min-h-0 flex-1 overflow-auto p-5">
			<!-- Import -->
			<section v-if="tab === 'Import'" class="max-w-4xl">
				<p class="mb-4 text-base text-ink-gray-6">
					Upload a CSV with headers like Name, Email, Mobile, Company, Title. Every list belongs to a campaign, and anyone already in CRM
					(same mobile, last 10 digits, or same email) is skipped and listed below.
				</p>
				<div class="grid gap-4 sm:grid-cols-2">
					<div class="sm:col-span-2">
						<label for="list-file" class="mb-1.5 block text-xs text-ink-gray-5">CSV file</label>
						<input id="list-file" type="file" accept=".csv,text/csv" class="block w-full text-sm" @change="pickFile" />
					</div>
					<FormControl type="select" label="Campaign" :options="campaignOptions" v-model="campaign" />
					<FormControl v-if="!campaign" label="…or a new campaign" v-model="newCampaign" placeholder="List – IndiaMART machinery Oct" />
				</div>
				<div class="mt-4 flex gap-2">
					<Button label="Check the file" :disabled="!csv || busy" :loading="busy && dryRun" @click="run(true)" />
					<Button variant="solid" :label="preview ? `Import ${preview.created} leads` : 'Import'" :disabled="!preview || !preview.created || busy" :loading="busy && !dryRun" @click="run(false)" />
				</div>
				<p v-if="error" class="mt-3 text-sm text-ink-red-4">{{ error }}</p>

				<div v-if="result" class="mt-6">
					<p class="rounded-md bg-surface-gray-1 p-3 text-base text-ink-gray-8" role="status">
						{{ result.rows }} rows · <strong>{{ result.created }} {{ dryRun ? 'would be imported' : 'imported' }}</strong> ·
						{{ result.duplicates.length }} duplicates · {{ result.errors.length }} unusable
						<template v-if="!dryRun"> · campaign {{ result.campaign }} · batch {{ result.batch }}</template>
					</p>
					<h3 v-if="result.duplicates.length" class="mt-4 mb-2 text-base font-semibold text-ink-gray-8">Skipped as duplicates</h3>
					<SimpleTable v-if="result.duplicates.length" :columns="DUP_COLUMNS" :rows="result.duplicates" row-key="row" />
					<h3 v-if="result.errors.length" class="mt-4 mb-2 text-base font-semibold text-ink-gray-8">Rows that can't be imported</h3>
					<SimpleTable v-if="result.errors.length" :columns="ERROR_COLUMNS" :rows="result.errors" row-key="row" />
				</div>
			</section>

			<!-- Duplicates -->
			<section v-else-if="tab === 'Duplicates'" class="max-w-5xl">
				<p class="mb-4 text-base text-ink-gray-6">Leads sharing a mobile (last 10 digits) or an email. Pick the one to keep; the others are merged into it — notes, tasks, emails and deals move across, and its empty fields are filled from theirs.</p>
				<p v-if="dups.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ dups.error.message }}</p>
				<p v-else-if="dups.loaded && !dups.data.length" class="rounded-md border border-dashed border-outline-gray-2 p-6 text-center text-ink-gray-5">No duplicates found.</p>
				<fieldset v-for="group in dups.data || []" :key="group.kind + group.key" class="mb-4 rounded-lg border border-outline-gray-2 p-3">
					<legend class="px-1 text-sm text-ink-gray-5">Same {{ group.kind }}: <span class="font-mono text-ink-gray-8">{{ group.key }}</span></legend>
					<label v-for="lead in group.leads" :key="lead.name" class="flex items-center gap-3 rounded px-2 py-1.5 hover:bg-surface-gray-1">
						<input type="radio" :name="`keep-${group.kind}-${group.key}`" :value="lead.name" v-model="keep[group.kind + group.key]" />
						<router-link :to="{ name: 'Lead', params: { leadId: lead.name } }" class="font-medium text-ink-gray-9 hover:underline">{{ lead.lead_name || lead.name }}</router-link>
						<span class="text-sm text-ink-gray-6">{{ [lead.organization, lead.email, lead.mobile_no].filter(Boolean).join(' · ') }}</span>
						<span class="ml-auto text-sm text-ink-gray-5">{{ lead.status }} · {{ lead.source }} · {{ date(lead.creation) }}</span>
					</label>
					<div class="mt-2 flex items-center gap-3">
						<Button
							label="Merge the others into the one picked"
							:disabled="!keep[group.kind + group.key]"
							:loading="merging === group.kind + group.key"
							@click="merge(group)"
						/>
						<span v-if="mergeError[group.kind + group.key]" class="text-sm text-ink-red-4">{{ mergeError[group.kind + group.key] }}</span>
					</div>
				</fieldset>
			</section>

			<!-- Apollo -->
			<section v-else class="max-w-3xl">
				<p class="mb-4 text-base text-ink-gray-6">Push a campaign's leads (those with an email) into an Apollo sequence. Replies come back as Cold Email (Apollo) leads on the hourly sync.</p>
				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl type="select" label="Campaign" :options="campaignOptions" v-model="pushCampaign" />
					<FormControl type="select" label="Apollo sequence" :options="sequenceOptions" v-model="sequence" />
				</div>
				<div class="mt-4 flex items-center gap-2">
					<Button label="Load sequences" :loading="loadingSequences" @click="loadSequences" />
					<Button variant="solid" label="Push to sequence" :disabled="!pushCampaign || !sequence" :loading="pushing" @click="push" />
				</div>
				<p v-if="pushMessage" class="mt-3 text-sm" :class="pushFailed ? 'text-ink-red-4' : 'text-ink-green-3'" role="status">{{ pushMessage }}</p>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Button, FormControl } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import PageTabs from '../components/PageTabs.vue'
import { MARKETING_TABS } from '../components/tabs'
import { call, get } from '../api'
import { useQuery } from '../useQuery'
import SimpleTable from './SimpleTable.vue'
import { date, options, readFile } from './format'

const TABS = ['Import', 'Duplicates', 'Apollo']
const DUP_COLUMNS = [
	{ key: 'row', label: 'Row' },
	{ key: 'name', label: 'Name' },
	{ key: 'email', label: 'Email' },
	{ key: 'mobile_no', label: 'Mobile' },
	{ key: 'reason', label: 'Why' },
	{ key: 'matches', label: 'Existing lead', format: (v) => (v && v.length ? v.join(', ') : '—') },
]
const ERROR_COLUMNS = [
	{ key: 'row', label: 'Row' },
	{ key: 'error', label: 'Problem' },
]

const route = useRoute()
const tab = ref(TABS.includes(route.query.tab) ? route.query.tab : 'Import')
const opts = useQuery('ob_revops.marketing.campaigns.get_options', () => ({}))
const campaignOptions = computed(() => options(opts.data?.campaigns, 'Pick a campaign'))

// import
const csv = ref('')
const campaign = ref('')
const newCampaign = ref('')
const preview = ref(null)
const result = ref(null)
const busy = ref(false)
const dryRun = ref(true)
const error = ref('')

watch([csv, campaign, newCampaign], () => (preview.value = null))

async function pickFile(event) {
	const file = event.target.files?.[0]
	error.value = ''
	result.value = null
	csv.value = file ? await readFile(file) : ''
}

async function run(dry) {
	busy.value = true
	dryRun.value = dry
	error.value = ''
	try {
		const data = await call('ob_revops.marketing.lists.import_leads', { csv_text: csv.value, campaign: campaign.value || null, new_campaign: campaign.value ? null : newCampaign.value, dry_run: dry ? 1 : 0 })
		result.value = data
		preview.value = dry ? data : null
		if (!dry) opts.reload()
	} catch (e) {
		error.value = e.message
	} finally {
		busy.value = false
	}
}

// duplicates
const dups = useQuery('ob_revops.marketing.lists.find_duplicates', () => ({}))
const keep = reactive({})
const merging = ref('')
const mergeError = reactive({})

async function merge(group) {
	const id = group.kind + group.key
	const primary = keep[id]
	merging.value = id
	mergeError[id] = ''
	try {
		await call('ob_revops.marketing.lists.merge_leads', { primary, duplicates: group.leads.map((l) => l.name).filter((n) => n !== primary) })
		dups.reload()
	} catch (e) {
		mergeError[id] = e.message
	} finally {
		merging.value = ''
	}
}

// apollo
const pushCampaign = ref('')
const sequence = ref('')
const sequences = ref([])
const sequenceOptions = computed(() => options(sequences.value.map((s) => ({ label: s.name, value: s.id })), 'Load sequences first'))
const loadingSequences = ref(false)
const pushing = ref(false)
const pushMessage = ref('')
const pushFailed = ref(false)

async function loadSequences() {
	loadingSequences.value = true
	pushMessage.value = ''
	try {
		sequences.value = await get('ob_revops.marketing.connectors.apollo.list_sequences')
	} catch (e) {
		pushFailed.value = true
		pushMessage.value = e.message
	} finally {
		loadingSequences.value = false
	}
}

async function push() {
	pushing.value = true
	pushMessage.value = ''
	try {
		const r = await call('ob_revops.marketing.connectors.apollo.push_campaign_to_sequence', { campaign: pushCampaign.value, sequence_id: sequence.value })
		pushFailed.value = false
		pushMessage.value = `${r.added} added to the sequence${r.skipped.length ? `; ${r.skipped.length} skipped for having no email` : ''}.`
	} catch (e) {
		pushFailed.value = true
		pushMessage.value = e.message
	} finally {
		pushing.value = false
	}
}
</script>
