<template>
	<div class="flex h-full flex-col overflow-hidden">
		<PageHeader>
			<template #left-header>
				<span class="text-lg font-medium text-ink-gray-9">Ad & Organic Data</span>
			</template>
			<template #right-header>
				<div class="flex gap-1" role="tablist" aria-label="Section">
					<Button v-for="t in TABS" :key="t" role="tab" :aria-selected="tab === t" :variant="tab === t ? 'subtle' : 'ghost'" :label="t" @click="tab = t" />
				</div>
			</template>
		</PageHeader>

		<div class="min-h-0 flex-1 overflow-auto p-5">
			<!-- CSV import -->
			<section v-if="tab === 'Spend import'" class="max-w-4xl">
				<p class="mb-4 text-base text-ink-gray-6">
					Upload the platform's own daily export (a report with a Day / Start Date column). Re-importing the same days updates them; spend in USD or EUR
					is converted to INR at the Currency Exchange rate for that day.
				</p>
				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl type="select" label="Platform" :options="PLATFORMS" v-model="platform" />
					<div>
						<label for="spend-file" class="mb-1.5 block text-xs text-ink-gray-5">Export file (CSV)</label>
						<input id="spend-file" type="file" accept=".csv,text/csv" class="block w-full text-sm" @change="pickFile" />
					</div>
				</div>
				<p class="mt-2 text-sm text-ink-gray-5">{{ HINTS[platform] }}</p>
				<Button class="mt-4" variant="solid" label="Import spend" :disabled="!csv" :loading="importing" @click="importCsv" />
				<p v-if="importError" class="mt-3 text-sm text-ink-red-4" role="alert">{{ importError }}</p>
				<div v-if="importResult" class="mt-4">
					<p class="rounded-md bg-surface-gray-1 p-3 text-base" role="status">
						{{ importResult.imported }} rows imported · {{ importResult.skipped }} skipped (totals, blanks) · {{ importResult.errors.length }} failed
					</p>
					<SimpleTable v-if="importResult.errors.length" class="mt-3" :columns="ERROR_COLUMNS" :rows="importResult.errors" row-key="row" />
				</div>
			</section>

			<!-- Integrations -->
			<section v-else-if="tab === 'Integrations'" class="max-w-5xl">
				<p v-if="integrations.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ integrations.error.message }}</p>
				<p class="mb-4 text-base text-ink-gray-6">
					Each platform syncs daily (lead forms and Apollo replies hourly) once it is enabled. Google and LinkedIn connect with a sign-in; Meta, Apollo and the
					Google Ads developer token are pasted. Pasted credentials are stored encrypted and never shown again — leave a field empty to keep what is stored.
				</p>
				<h3 class="mb-2 text-sm font-medium text-ink-gray-7">Connections</h3>
				<p v-if="connectMessage" class="mb-3 text-sm" :class="connectMessage.bad ? 'text-ink-red-4' : 'text-ink-green-3'" role="status">{{ connectMessage.text }}</p>
				<div class="mb-6 grid gap-3 sm:grid-cols-3">
					<article v-for="p in providers.data || []" :key="p.provider" class="rounded-lg border border-outline-gray-2 p-3">
						<div class="flex items-center gap-2">
							<span class="font-medium text-ink-gray-9">{{ p.provider }}</span>
							<Badge :label="p.connected_by ? 'Connected' : 'Not connected'" :theme="p.connected_by ? 'green' : 'gray'" variant="subtle" />
						</div>
						<p class="mt-1 text-xs text-ink-gray-5">{{ p.platforms.join(' · ') }}</p>
						<p v-if="p.connected_by" class="mt-2 text-sm text-ink-gray-6">By {{ p.connected_by }} on {{ dateTime(p.connected_on) }}</p>
						<p v-if="p.reconnect_by" class="mt-1 text-sm" :class="soon(p.reconnect_by) ? 'text-ink-red-4' : 'text-ink-gray-5'">Reconnect before {{ dateTime(p.reconnect_by) }}</p>
						<div v-if="!p.has_client || editingClient === p.provider" class="mt-3 grid gap-2">
							<FormControl label="OAuth client ID" v-model="clients[p.provider].client_id" autocomplete="off" />
							<FormControl type="password" label="OAuth client secret" v-model="clients[p.provider].client_secret" autocomplete="new-password" :placeholder="p.has_client ? '•••••• keep stored' : ''" />
							<Button label="Save client" :loading="connecting === p.provider" @click="saveClient(p.provider)" />
						</div>
						<p v-if="p.redirect_uri" class="mt-2 break-all text-xs text-ink-gray-5">Redirect URI: {{ p.redirect_uri }}</p>
						<div v-if="p.has_client" class="mt-3 flex flex-wrap gap-2">
							<Button variant="solid" :label="p.connected_by ? 'Reconnect' : 'Connect'" :loading="connecting === p.provider" @click="connect(p.provider)" />
							<Button v-if="p.connected_by" label="Disconnect" @click="disconnect(p.provider)" />
							<Button v-if="editingClient !== p.provider" variant="ghost" label="Change client" @click="editingClient = p.provider" />
						</div>
					</article>
				</div>
				<details v-for="row in integrations.data || []" :key="row.platform" class="mb-3 rounded-lg border border-outline-gray-2" :open="openPlatform === row.platform" @toggle="onToggle(row.platform, $event)">
					<summary class="flex cursor-pointer items-center gap-3 p-3">
						<span class="font-medium text-ink-gray-9">{{ row.platform }}</span>
						<Badge :label="row.enabled ? 'Enabled' : 'Off'" :theme="row.enabled ? 'green' : 'gray'" variant="subtle" />
						<Badge v-if="row.logs[0]" :label="`Last run ${row.logs[0].status}`" :theme="row.logs[0].status === 'Failed' ? 'red' : row.logs[0].status === 'Success' ? 'green' : 'orange'" variant="subtle" />
						<span class="ml-auto text-sm text-ink-gray-5">{{ row.last_synced_at ? `Synced ${dateTime(row.last_synced_at)}` : 'Never synced' }}</span>
					</summary>
					<div class="border-t border-outline-gray-2 p-4">
						<div class="grid gap-4 sm:grid-cols-3">
							<FormControl type="checkbox" label="Enabled" v-model="forms[row.platform].enabled" />
							<FormControl v-for="f in settingFields(row.platform)" :key="f.key" :label="f.label" v-model="forms[row.platform][f.key]" :description="f.hint" />
						</div>
						<FormControl
							v-if="CONVERSIONS.includes(row.platform)"
							class="mt-4"
							type="textarea"
							label="Conversion events (one per line: New / MQL / Qualified / Demo / Won = platform event)"
							v-model="forms[row.platform].conversion_actions"
							:placeholder="CONVERSION_EXAMPLES[row.platform]"
						/>
						<div v-if="CONVERSIONS.includes(row.platform)" class="mt-4 grid gap-4 sm:grid-cols-3">
							<FormControl
								type="checkbox"
								label="Test mode"
								v-model="forms[row.platform].test_mode"
								description="Meta test events, Google validate-only; marked Tested. LinkedIn sends nothing."
							/>
							<FormControl
								v-if="row.platform === 'Meta Ads' && forms[row.platform].test_mode"
								label="Meta test event code"
								v-model="forms[row.platform].test_event_code"
								description="Events Manager > Test events."
							/>
						</div>
						<p v-if="PROVIDER_OF[row.platform]" class="mt-4 text-sm text-ink-gray-6">
							Signs in through the {{ PROVIDER_OF[row.platform] }} connection above{{ row.connected_by ? ` (${row.connected_by})` : ' — not connected yet' }}.
						</p>
						<h3 v-if="credentialFields(row.platform).length" class="mt-4 mb-2 text-sm font-medium text-ink-gray-7">Credentials</h3>
						<div v-if="credentialFields(row.platform).length" class="grid gap-4 sm:grid-cols-3">
							<FormControl
								v-for="c in credentialFields(row.platform)"
								:key="c.key"
								type="password"
								autocomplete="new-password"
								:label="`${c.label}${row.credentials[c.key] ? ' (stored)' : ''}`"
								:placeholder="row.credentials[c.key] ? '•••••• keep stored' : 'not set'"
								v-model="forms[row.platform][c.key]"
							/>
						</div>
						<div class="mt-4 flex flex-wrap items-center gap-2">
							<Button variant="solid" label="Save" :loading="saving === row.platform" @click="save(row.platform)" />
							<Button v-for="job in row.jobs" :key="job" :label="`Sync ${job} now`" :disabled="!row.enabled" :loading="syncing === row.platform + job" @click="syncNow(row.platform, job)" />
							<span v-if="messages[row.platform]" class="text-sm" :class="messages[row.platform].bad ? 'text-ink-red-4' : 'text-ink-green-3'" role="status">{{ messages[row.platform].text }}</span>
						</div>
						<h3 v-if="row.logs.length" class="mt-4 mb-2 text-sm font-medium text-ink-gray-7">Recent runs</h3>
						<SimpleTable v-if="row.logs.length" :columns="LOG_COLUMNS" :rows="row.logs" row-key="name" />
					</div>
				</details>
			</section>

			<!-- Website capture -->
			<section v-else class="max-w-3xl text-base text-ink-gray-7">
				<h2 class="mb-2 text-base font-semibold text-ink-gray-8">onebook.app snippet</h2>
				<p class="mb-2">Add to every page of onebook.app. It keeps the first visit's UTMs and click ids for 90 days and sends them with each form.</p>
				<pre class="overflow-x-auto rounded-md bg-surface-gray-1 p-3 text-sm">{{ snippet }}</pre>
				<p class="mt-2">Mark each form with its offer — <code>&lt;form data-ob-offer="Process Audit"&gt;</code> — with inputs named first_name, email, mobile_no, organization, heard_about_us, consent, a hidden empty <code>nickname</code> input, and a <code>data-ob-consent-text</code> element holding the consent wording. WhatsApp buttons use onechat's tracked chat links.</p>
				<p class="mt-2">The CRM site must allow onebook.app in <code>allow_cors</code> (site config).</p>
				<h2 class="mt-6 mb-2 text-base font-semibold text-ink-gray-8">Google Ads lead form webhook</h2>
				<pre class="overflow-x-auto rounded-md bg-surface-gray-1 p-3 text-sm">{{ origin }}/api/method/ob_revops.marketing.connectors.google.lead_form_webhook</pre>
				<p class="mt-2">Use the Google Ads integration's Webhook Key as the key in Google Ads.</p>
				<h2 class="mt-6 mb-2 text-base font-semibold text-ink-gray-8">Meta lead ads</h2>
				<p>Use CRM's own Facebook lead sync (CRM settings → Lead Syncing). Then set the Campaign and Offer on each Facebook Lead Form in Desk; synced leads keep the Facebook source and get them.</p>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Badge, Button, FormControl } from 'frappe-ui'
import PageHeader from '../components/PageHeader.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'
import SimpleTable from './SimpleTable.vue'
import { dateTime, readFile } from './format'

const TABS = ['Spend import', 'Integrations', 'Website capture']
const PLATFORMS = ['Google Ads', 'Meta Ads', 'LinkedIn Ads', 'YouTube Ads', 'Other']
const HINTS = {
	'Google Ads': 'Reports → a campaign or ad group report segmented by Day; download as CSV. Title rows and the Total row are skipped.',
	'Meta Ads': 'Ads Manager → Reports → breakdown by Day, level Ad; export CSV. The currency is read from "Amount spent (USD)".',
	'LinkedIn Ads': 'Campaign Manager → Export → Campaign performance, time breakdown Daily. US dates (M/D/YYYY) are read as such.',
	'YouTube Ads': 'Same as Google Ads, for video campaigns.',
	Other: 'Columns: Date, Campaign, Campaign ID, Impressions, Clicks, Spend, Currency, Leads.',
}
const CONVERSIONS = ['Google Ads', 'Meta Ads', 'LinkedIn Ads']
// Meta takes event names; Google and LinkedIn take their conversion action ids.
const CONVERSION_EXAMPLES = {
	'Meta Ads': 'New = Lead\nMQL = MQL\nQualified = Qualified\nDemo = Demo\nWon = Purchase',
	'Google Ads': 'MQL = 554\nQualified = 555\nWon = 556',
	'LinkedIn Ads': 'Qualified = 987\nWon = 988',
}
const ERROR_COLUMNS = [
	{ key: 'row', label: 'Row' },
	{ key: 'error', label: 'Problem' },
]
const LOG_COLUMNS = [
	{ key: 'job', label: 'Job' },
	{ key: 'status', label: 'Status' },
	{ key: 'rows', label: 'Rows', num: true },
	{ key: 'started_at', label: 'Started', format: dateTime },
	{ key: 'error', label: 'Error' },
]
const SETTINGS = {
	'Google Ads': [
		['account_id', 'Customer ID'],
		['login_customer_id', 'Manager (login) customer ID'],
	],
	'Meta Ads': [
		['account_id', 'Ad account ID'],
		['property_id', 'Dataset ID (Conversions API)'],
		['api_version', 'Graph API version', 'Default v23.0'],
	],
	'LinkedIn Ads': [
		['account_id', 'Sponsored account ID'],
		['api_version', 'LinkedIn-Version', 'YYYYMM, default 202609'],
	],
	Apollo: [['account_id', 'Sending email account ID']],
	GA4: [['property_id', 'Property ID']],
	'Search Console': [['property_id', 'Site', 'sc-domain:onebook.app or https://onebook.app/']],
	YouTube: [['property_id', 'Channel ID', 'Empty = the authorised channel']],
	Instagram: [
		['property_id', 'Instagram user ID'],
		['api_version', 'Graph API version'],
	],
	'LinkedIn Page': [
		['property_id', 'Organization ID'],
		['api_version', 'LinkedIn-Version'],
	],
}
// Google and LinkedIn sign in through a connection (marketing/oauth.py); only what no
// sign-in issues is pasted here.
const PROVIDER_OF = {
	'Google Ads': 'Google',
	GA4: 'Google',
	'Search Console': 'Google',
	YouTube: 'Google',
	'LinkedIn Ads': 'LinkedIn Ads',
	'LinkedIn Page': 'LinkedIn Page',
}
const CREDENTIALS = {
	'Google Ads': ['developer_token', 'webhook_key'],
	'Meta Ads': ['access_token'],
	Apollo: ['api_key'],
	Instagram: ['access_token'],
}
const CREDENTIAL_LABELS = {
	api_key: 'API key',
	access_token: 'System User token',
	developer_token: 'Developer token',
	webhook_key: 'Lead form webhook key',
}

const tab = ref('Spend import')

// CSV
const platform = ref('Google Ads')
const csv = ref('')
const importing = ref(false)
const importError = ref('')
const importResult = ref(null)

async function pickFile(event) {
	const file = event.target.files?.[0]
	importResult.value = null
	csv.value = file ? await readFile(file) : ''
}

async function importCsv() {
	importing.value = true
	importError.value = ''
	try {
		importResult.value = await call('ob_revops.marketing.spend.import_spend_csv', { csv_text: csv.value, platform: platform.value })
	} catch (e) {
		importError.value = e.message
	} finally {
		importing.value = false
	}
}

// Integrations
const integrations = useQuery('ob_revops.marketing.sync.get_integrations', () => ({}))
const forms = reactive({})
const messages = reactive({})
const saving = ref('')
const syncing = ref('')
const openPlatform = ref(null)

watch(
	() => integrations.data,
	(rows) => {
		for (const row of rows || []) {
			forms[row.platform] = {
				enabled: !!row.enabled,
				account_id: row.account_id || '',
				property_id: row.property_id || '',
				login_customer_id: row.login_customer_id || '',
				api_version: row.api_version || '',
				sync_days: row.sync_days || '',
				conversion_actions: row.conversion_actions || '',
				test_mode: !!row.test_mode,
				test_event_code: row.test_event_code || '',
			}
		}
	},
)

const SYNC_DAYS = ['sync_days', 'Days to re-read', 'Default 3. Set 90 once and sync to backfill history.']
const settingFields = (p) => [...(SETTINGS[p] || []), SYNC_DAYS].map(([key, label, hint]) => ({ key, label, hint }))
const credentialFields = (p) => (CREDENTIALS[p] || []).map((key) => ({ key, label: CREDENTIAL_LABELS[key] }))

function onToggle(p, event) {
	if (event.target.open) openPlatform.value = p
}

async function save(p) {
	saving.value = p
	messages[p] = null
	try {
		await call('ob_revops.marketing.sync.save_integration', { platform: p, values: { ...forms[p], enabled: forms[p].enabled ? 1 : 0, test_mode: forms[p].test_mode ? 1 : 0 } })
		messages[p] = { text: 'Saved' }
		integrations.reload()
	} catch (e) {
		messages[p] = { text: e.message, bad: true }
	} finally {
		saving.value = ''
	}
}

async function syncNow(p, job) {
	syncing.value = p + job
	messages[p] = null
	try {
		await call('ob_revops.marketing.sync.sync_now', { platform: p, job })
		messages[p] = { text: 'Queued — the run shows below in a minute.' }
		setTimeout(() => integrations.reload(), 8000)
	} catch (e) {
		messages[p] = { text: e.message, bad: true }
	} finally {
		syncing.value = ''
	}
}

// Connections
const providers = useQuery('ob_revops.marketing.oauth.get_providers', () => ({}))
const clients = reactive({})
const connecting = ref('')
const editingClient = ref('')
const connectMessage = ref(null)

watch(
	() => providers.data,
	(rows) => {
		for (const row of rows || []) clients[row.provider] ||= { client_id: '', client_secret: '' }
	},
	{ immediate: true },
)

const soon = (day) => new Date(day) - new Date() < 30 * 24 * 3600 * 1000

async function saveClient(provider) {
	connecting.value = provider
	connectMessage.value = null
	try {
		await call('ob_revops.marketing.oauth.save_client', { provider, ...clients[provider] })
		clients[provider] = { client_id: '', client_secret: '' }
		editingClient.value = ''
		providers.reload()
	} catch (e) {
		connectMessage.value = { text: e.message, bad: true }
	} finally {
		connecting.value = ''
	}
}

async function connect(provider) {
	connecting.value = provider
	try {
		window.location.href = await call('ob_revops.marketing.oauth.start', { provider })
	} catch (e) {
		connectMessage.value = { text: e.message, bad: true }
		connecting.value = ''
	}
}

async function disconnect(provider) {
	await call('ob_revops.marketing.oauth.disconnect', { provider })
	providers.reload()
	integrations.reload()
}

// Frappe's OAuth callback sends the person back here with ?connected=<provider>.
async function finishConnect() {
	const url = new URL(window.location.href)
	const provider = url.searchParams.get('connected')
	if (!provider) return
	tab.value = 'Integrations'
	url.searchParams.delete('connected')
	window.history.replaceState(window.history.state, '', url)
	try {
		await call('ob_revops.marketing.oauth.confirm', { provider })
		connectMessage.value = { text: `${provider} connected.` }
	} catch (e) {
		connectMessage.value = { text: e.message, bad: true }
	}
	providers.reload()
	integrations.reload()
}
finishConnect()

const origin = window.location.origin
const snippet = computed(() => `<script src="${origin}/assets/ob_revops/js/ob_capture.js"\n        data-endpoint="${origin}" defer><\/script>`)
</script>
