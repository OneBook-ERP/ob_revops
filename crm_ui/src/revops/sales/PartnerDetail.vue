<template>
	<div class="min-h-0 flex-1 overflow-auto p-5">
		<p v-if="state.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ state.error.message }}</p>
		<template v-else-if="data">
			<div class="mb-6 grid gap-3 sm:grid-cols-4">
				<div v-for="t in TILES" :key="t.label" class="rounded-lg border border-outline-gray-2 p-3">
					<div class="text-sm text-ink-gray-5">{{ t.label }}</div>
					<div class="text-xl font-semibold tabular-nums text-ink-gray-9">{{ t.value }}</div>
				</div>
			</div>

			<section aria-labelledby="partner-terms" class="max-w-4xl rounded-lg border border-outline-gray-2 p-4">
				<div class="mb-3 flex items-center gap-3">
					<h2 id="partner-terms" class="text-base font-semibold text-ink-gray-8">Partnership</h2>
					<router-link v-if="data.partner.crm_lead" :to="{ name: 'Lead', params: { leadId: data.partner.crm_lead } }" class="text-sm text-ink-gray-5 underline hover:text-ink-gray-8">
						Partner lead — notes, tasks, calls
					</router-link>
					<Button class="ml-auto" variant="solid" label="Save" :loading="saving" :disabled="!dirty" @click="save" />
				</div>
				<div class="grid gap-4 sm:grid-cols-3">
					<FormControl type="select" label="Category" :options="options?.categories || []" v-model="form.partner_category" />
					<FormControl type="select" label="Kind" :options="options?.kinds || []" v-model="form.partner_kind" />
					<FormControl type="select" label="Profession" :options="toOptions(options?.professions, '—')" v-model="form.profession" />
					<FormControl type="select" label="Status" :options="options?.statuses || []" v-model="form.partner_status" />
					<FormControl type="select" label="OneBook owner" :options="userOptions" v-model="form.partner_owner" />
					<FormControl type="select" label="Payout" :options="toOptions(options?.payout_bases, 'Settings default')" v-model="form.payout_basis" />
					<FormControl v-if="data.sees_money && isPercent" type="number" label="Commission %" v-model="form.commission_rate" />
					<FormControl v-if="data.sees_money && form.payout_basis === 'Fixed per Deal'" type="number" label="Fixed payout per deal" v-model="form.payout_amount" />
					<FormControl type="date" label="Agreement signed on" v-model="form.agreement_signed_on" />
					<FormControl type="date" label="Agreement valid until" v-model="form.agreement_valid_until" />
					<FormControl label="Email" type="email" v-model="form.partner_email" />
					<FormControl label="Mobile" v-model="form.partner_mobile" />
				</div>
				<p v-if="message" class="mt-3 text-sm" :class="message.bad ? 'text-ink-red-4' : 'text-ink-green-3'" role="status">{{ message.text }}</p>
			</section>

			<section aria-labelledby="partner-deals" class="mt-6">
				<h2 id="partner-deals" class="mb-2 text-base font-semibold text-ink-gray-8">Deals they brought</h2>
				<p v-if="!data.deals.length" class="text-sm text-ink-gray-5">No deals yet.</p>
				<SimpleTable v-else :columns="DEAL_COLUMNS" :rows="data.deals" :link="(row) => ({ name: 'Deal', params: { dealId: row.name } })" />
			</section>

			<section aria-labelledby="partner-leads" class="mt-6">
				<h2 id="partner-leads" class="mb-2 text-base font-semibold text-ink-gray-8">Leads they referred</h2>
				<p v-if="!data.leads.length" class="text-sm text-ink-gray-5">No leads yet. Set Referral Partner on a lead or deal to credit them.</p>
				<SimpleTable v-else :columns="LEAD_COLUMNS" :rows="data.leads" :link="(row) => ({ name: 'Lead', params: { leadId: row.name } })" />
			</section>
		</template>
	</div>
</template>

<script setup>
// Props: name — Sales Partner; options — partners.get_options. Emits changed after a save.
import { computed, ref, watch } from 'vue'
import { Button, FormControl } from 'frappe-ui'
import { call } from '../api'
import { useQuery } from '../useQuery'
import SimpleTable from '../marketing/SimpleTable.vue'
import { date, money, number, options as toOptions } from '../marketing/format'

const props = defineProps({ name: { type: String, required: true }, options: { type: Object, default: null } })
const emit = defineEmits(['changed'])

const FIELDS = [
	'partner_category',
	'partner_kind',
	'profession',
	'partner_status',
	'partner_owner',
	'payout_basis',
	'commission_rate',
	'payout_amount',
	'agreement_signed_on',
	'agreement_valid_until',
	'partner_email',
	'partner_mobile',
]
const LEAD_COLUMNS = [
	{ key: 'lead_name', label: 'Lead' },
	{ key: 'organization', label: 'Organisation' },
	{ key: 'status', label: 'Stage' },
	{ key: 'lead_owner', label: 'Owner' },
	{ key: 'creation', label: 'Created', format: date },
]

const state = useQuery('ob_revops.sales.partners.get_partner', () => ({ name: props.name }))
const data = computed(() => state.data)
const form = ref({})
const saving = ref(false)
const message = ref(null)

watch(
	() => state.data,
	(value) => {
		if (value) form.value = Object.fromEntries(FIELDS.map((f) => [f, value.partner[f] ?? '']))
	},
	{ immediate: true },
)

const dirty = computed(() => !!data.value && FIELDS.some((f) => `${form.value[f] ?? ''}` !== `${data.value.partner[f] ?? ''}`))
const isPercent = computed(() => ['', '% of Implementation Fee', '% of First-Year Value'].includes(form.value.payout_basis || ''))
const userOptions = computed(() => toOptions((props.options?.users || []).map((u) => ({ label: u.full_name || u.name, value: u.name })), 'No owner'))

const DEAL_COLUMNS = computed(() => [
	{ key: 'organization', label: 'Organisation' },
	{ key: 'status', label: 'Stage' },
	{ key: 'deal_value', label: 'First-year value', format: money, num: true },
	...(data.value?.sees_money ? [{ key: 'commission_amount', label: 'Commission', format: money, num: true }] : []),
	{ key: 'deal_owner', label: 'Owner' },
])

const TILES = computed(() => {
	const deals = data.value?.deals || []
	const won = deals.filter((d) => d.status === 'Won')
	const tiles = [
		{ label: 'Leads referred', value: number(data.value?.leads.length || 0) },
		{ label: 'Deals', value: number(deals.length) },
		{ label: 'Won value', value: money(won.reduce((sum, d) => sum + (d.deal_value || 0), 0)) },
	]
	if (data.value?.sees_money) tiles.push({ label: 'Commission earned', value: money(won.reduce((sum, d) => sum + (d.commission_amount || 0), 0)) })
	return tiles
})

async function save() {
	saving.value = true
	message.value = null
	try {
		await call('ob_revops.sales.partners.save_partner', { name: props.name, values: form.value })
		message.value = { text: 'Saved' }
		state.reload()
		emit('changed')
	} catch (e) {
		message.value = { text: e.message, bad: true }
	} finally {
		saving.value = false
	}
}
</script>
