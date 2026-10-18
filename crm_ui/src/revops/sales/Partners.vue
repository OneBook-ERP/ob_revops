<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<router-link v-if="selected" :to="{ name: 'Partners' }" class="text-lg font-medium text-ink-gray-5 hover:text-ink-gray-8">Partners</router-link>
					<span v-else class="text-lg font-medium text-ink-gray-9">Partners</span>
					<template v-if="selected">
						<span class="text-ink-gray-4">/</span>
						<span class="text-lg font-medium text-ink-gray-9">{{ selected }}</span>
					</template>
				</div>
			</template>
			<template #right-header>
				<div v-if="!selected" class="flex gap-1" role="tablist" aria-label="Section">
					<Button v-for="t in TABS" :key="t" role="tab" :aria-selected="tab === t" :variant="tab === t ? 'subtle' : 'ghost'" :label="t" @click="tab = t" />
				</div>
				<Button v-if="!selected" variant="solid" label="New partner" @click="newOpen = true" />
			</template>
		</LayoutHeader>

		<PartnerDetail v-if="selected" :key="selected" :name="selected" :options="options.data" @changed="partners.reload()" />

		<div v-else class="min-h-0 flex-1 overflow-auto p-5">
			<template v-if="tab === 'Partners'">
				<div class="mb-4 flex flex-wrap gap-3">
					<FormControl type="select" :options="toOptions(options.data?.categories, 'All categories')" v-model="filters.partner_category" aria-label="Category" />
					<FormControl type="select" :options="toOptions(options.data?.statuses, 'All statuses')" v-model="filters.partner_status" aria-label="Status" />
					<FormControl type="select" :options="toOptions(options.data?.professions, 'All professions')" v-model="filters.profession" aria-label="Profession" />
				</div>
				<p v-if="partners.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ partners.error.message }}</p>
				<p v-else-if="partners.loaded && !rows.length" class="rounded-md border border-dashed border-outline-gray-2 p-6 text-center text-ink-gray-5">
					No partners yet. Recruit them as leads of type Partner, then "Make partner" from the Partner leads tab.
				</p>
				<SimpleTable v-else :columns="COLUMNS" :rows="rows" :link="(row) => ({ name: 'Partners', params: { partner: row.name } })" />
			</template>

			<template v-else>
				<p class="mb-4 max-w-3xl text-base text-ink-gray-6">
					Leads of type Partner still being recruited. Notes, tasks, calls and WhatsApp stay on the lead; once a partner signs, make them a partner here.
				</p>
				<p v-if="partnerLeads.loaded && !partnerLeads.data?.length" class="rounded-md border border-dashed border-outline-gray-2 p-6 text-center text-ink-gray-5">No partner leads waiting.</p>
				<div v-else class="overflow-x-auto rounded-lg border border-outline-gray-2">
					<table class="w-full border-separate border-spacing-0 text-base">
						<thead>
							<tr class="text-left text-sm text-ink-gray-5">
								<th v-for="h in ['Lead', 'Organisation', 'Stage', 'Owner', 'Category', 'Profession', '']" :key="h" class="border-b border-outline-gray-2 px-3 py-2 font-medium">{{ h }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="lead in partnerLeads.data || []" :key="lead.name">
								<td class="border-b border-outline-gray-1 px-3 py-2">
									<router-link :to="{ name: 'Lead', params: { leadId: lead.name } }" class="font-medium text-ink-gray-9 hover:underline">{{ lead.lead_name || lead.name }}</router-link>
								</td>
								<td class="border-b border-outline-gray-1 px-3 py-2">{{ lead.organization || '—' }}</td>
								<td class="border-b border-outline-gray-1 px-3 py-2">{{ lead.status }}</td>
								<td class="border-b border-outline-gray-1 px-3 py-2">{{ lead.lead_owner || '—' }}</td>
								<td class="border-b border-outline-gray-1 px-3 py-2">
									<FormControl type="select" :options="options.data?.categories || []" v-model="choice(lead.name).category" :aria-label="`Category for ${lead.lead_name}`" />
								</td>
								<td class="border-b border-outline-gray-1 px-3 py-2">
									<FormControl type="select" :options="toOptions(options.data?.professions, '—')" v-model="choice(lead.name).profession" :aria-label="`Profession for ${lead.lead_name}`" />
								</td>
								<td class="border-b border-outline-gray-1 px-3 py-2 text-right">
									<Button label="Make partner" :loading="making === lead.name" @click="makePartner(lead.name)" />
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<p v-if="makeError" class="mt-3 text-sm text-ink-red-4" role="alert">{{ makeError }}</p>
			</template>
		</div>

		<Dialog v-model:open="newOpen" title="New partner" size="lg">
			<template #body-content>
				<FormControl label="Partner name" v-model="newName" placeholder="Kumar & Associates (CA)" />
				<p v-if="newError" class="mt-2 text-sm text-ink-red-4" role="alert">{{ newError }}</p>
			</template>
			<template #actions>
				<Button variant="solid" label="Create" :disabled="!newName.trim()" @click="createPartner" />
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Dialog, FormControl } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'
import SimpleTable from '../marketing/SimpleTable.vue'
import { money, number, options as toOptions } from '../marketing/format'
import PartnerDetail from './PartnerDetail.vue'

const TABS = ['Partners', 'Partner leads']
const route = useRoute()
const router = useRouter()
const selected = computed(() => route.params.partner || '')
const tab = ref('Partners')

const options = useQuery('ob_revops.sales.partners.get_options', () => ({}))
const partners = useQuery('ob_revops.sales.partners.get_partners', () => ({}))
const partnerLeads = useQuery('ob_revops.sales.partners.get_partner_leads', () => ({}))

const filters = reactive({ partner_category: '', partner_status: '', profession: '' })
const rows = computed(() => (partners.data || []).filter((row) => Object.entries(filters).every(([key, value]) => !value || row[key] === value)))

const COLUMNS = computed(() => [
	{ key: 'partner_name', label: 'Partner' },
	{ key: 'partner_category', label: 'Category' },
	{ key: 'profession', label: 'Profession' },
	{ key: 'partner_kind', label: 'Kind' },
	{ key: 'partner_status', label: 'Status' },
	{ key: 'payout_basis', label: 'Payout', format: (v) => v || 'Settings default' },
	{ key: 'leads', label: 'Leads', format: number, num: true },
	{ key: 'deals', label: 'Deals', format: number, num: true },
	{ key: 'won', label: 'Won', format: number, num: true },
	{ key: 'won_value', label: 'Won value', format: money, num: true },
	...(options.data?.sees_money ? [{ key: 'commission', label: 'Commission', format: money, num: true }] : []),
])

const choices = reactive({})
const choice = (lead) => (choices[lead] ||= { category: 'Referral', profession: '' })
const making = ref('')
const makeError = ref('')

async function makePartner(lead) {
	making.value = lead
	makeError.value = ''
	try {
		const name = await call('ob_revops.sales.partners.make_partner', { lead, ...choice(lead) })
		partners.reload()
		partnerLeads.reload()
		router.push({ name: 'Partners', params: { partner: name } })
	} catch (e) {
		makeError.value = e.message
	} finally {
		making.value = ''
	}
}

const newOpen = ref(false)
const newName = ref('')
const newError = ref('')

async function createPartner() {
	newError.value = ''
	try {
		const name = await call('ob_revops.sales.partners.save_partner', { values: { partner_name: newName.value.trim() } })
		newOpen.value = false
		newName.value = ''
		partners.reload()
		router.push({ name: 'Partners', params: { partner: name } })
	} catch (e) {
		newError.value = e.message
	}
}
</script>
