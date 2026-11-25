<template>
	<PartnerPage v-if="selected" :key="selected" :name="selected" :options="options.data" @changed="partners.reload()" />
	<template v-else>
		<LayoutHeader>
			<template #left-header>
				<Breadcrumbs :items="[{ label: __('Partners'), route: { name: 'Partners' } }]" />
			</template>
			<template #right-header>
				<TabButtons v-model="tab" :buttons="TABS.map((t) => ({ label: t, value: t }))" />
				<Button v-if="canCreate" variant="solid" :label="__('Create')" :iconLeft="LucidePlus" @click="newOpen = true" />
			</template>
		</LayoutHeader>

		<div class="flex flex-wrap items-center gap-2 px-3 pb-3 pt-3 sm:px-5">
			<div class="w-56">
				<FormControl v-model="search" type="text" :placeholder="tab === 'Partners' ? __('Search partners') : __('Search partner leads')">
					<template #prefix><LucideSearch class="h-4 w-4 text-ink-gray-5" /></template>
				</FormControl>
			</div>
			<template v-if="tab === 'Partners'">
				<div v-for="f in FILTERS" :key="f.key" class="w-44">
					<FormControl v-model="filters[f.key]" type="select" :options="toOptions(options.data?.[f.options], f.blank)" :aria-label="f.blank" />
				</div>
			</template>
			<span class="ml-auto text-sm text-ink-gray-5">{{ countLabel }}</span>
		</div>

		<ListView
			v-if="tab === 'Partners' && partnerRows.length"
			class="flex-1"
			:columns="partnerColumns"
			:rows="partnerRows"
			:options="{ getRowRoute: (row) => ({ name: 'Partners', params: { partner: row.name } }), selectable: false, showTooltip: true }"
			row-key="name"
		>
			<ListHeader class="mx-3 sm:mx-5" />
			<ListRows class="mx-3 sm:mx-5">
				<ListRow v-for="row in partnerRows" :key="row.name" v-slot="{ column, item }" :row="row">
					<ListRowItem :item="item" :align="column.align">
						<template #prefix>
							<Avatar v-if="column.key === 'partner_name'" :label="row.partner_name" size="sm" />
							<IndicatorIcon v-else-if="column.key === 'partner_status'" :class="STATUS_COLOR[row.partner_status]" />
						</template>
					</ListRowItem>
				</ListRow>
			</ListRows>
		</ListView>

		<ListView
			v-else-if="tab === 'Partner leads' && leadRows.length"
			class="flex-1"
			:columns="LEAD_COLUMNS"
			:rows="leadRows"
			:options="{ getRowRoute: (row) => ({ name: 'Lead', params: { leadId: row.name } }), selectable: false, showTooltip: true }"
			row-key="name"
		>
			<ListHeader class="mx-3 sm:mx-5" />
			<ListRows class="mx-3 sm:mx-5">
				<ListRow v-for="row in leadRows" :key="row.name" v-slot="{ column, item }" :row="row">
					<ListRowItem v-if="column.key === 'action'" :item="''" align="right">
						<Button v-if="canCreate" size="sm" :label="__('Make partner')" :loading="making === row.name" @click.stop.prevent="makePartner(row.name)" />
					</ListRowItem>
					<ListRowItem v-else :item="item" :align="column.align">
						<template #prefix>
							<Avatar v-if="column.key === 'lead_name'" :label="row.lead_name" size="sm" />
						</template>
					</ListRowItem>
				</ListRow>
			</ListRows>
		</ListView>

		<div v-else class="flex flex-1 flex-col items-center justify-center gap-3 text-ink-gray-5">
			<LucideUsers class="h-10 w-10" />
			<p class="text-lg">{{ emptyLabel }}</p>
		</div>
		<p v-if="makeError" class="px-5 pb-3 text-sm text-ink-red-4" role="alert">{{ makeError }}</p>

		<Dialog v-model:open="newOpen" :title="__('New partner')" size="lg">
			<template #body-content>
				<FormControl :label="__('Partner name')" v-model="newName" placeholder="Kumar & Associates (CA)" />
				<p v-if="newError" class="mt-2 text-sm text-ink-red-4" role="alert">{{ newError }}</p>
			</template>
			<template #actions>
				<Button variant="solid" class="w-full" :label="__('Create')" :disabled="!newName.trim()" @click="createPartner" />
			</template>
		</Dialog>
	</template>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Avatar, Breadcrumbs, Button, Dialog, FormControl, TabButtons } from 'frappe-ui'
import LucidePlus from '~icons/lucide/plus'
import LucideSearch from '~icons/lucide/search'
import LucideUsers from '~icons/lucide/users'
import { ListHeader, ListRow, ListRowItem, ListRows, ListView } from '@/revops/compat'
import LayoutHeader from '@/components/LayoutHeader.vue'
import IndicatorIcon from '@/components/Icons/IndicatorIcon.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'
import { money, number, options as toOptions } from '../marketing/format'
import PartnerPage from './PartnerPage.vue'
import { STATUS_COLOR } from './partnerStatus'

const TABS = ['Partners', 'Partner leads']
const FILTERS = [
	{ key: 'partner_category', options: 'categories', blank: 'All categories' },
	{ key: 'partner_status', options: 'statuses', blank: 'All statuses' },
	{ key: 'profession', options: 'professions', blank: 'All professions' },
]
const LEAD_COLUMNS = [
	{ label: 'Lead', key: 'lead_name', width: '14rem' },
	{ label: 'Organisation', key: 'organization', width: '14rem' },
	{ label: 'Stage', key: 'status', width: '10rem' },
	{ label: 'Owner', key: 'lead_owner', width: '14rem' },
	{ label: 'Mobile', key: 'mobile_no', width: '10rem' },
	{ label: '', key: 'action', width: '9rem', align: 'right' },
]

const route = useRoute()
const router = useRouter()
const selected = computed(() => route.params.partner || '')
const tab = ref('Partners')
const search = ref('')
const filters = reactive({ partner_category: '', partner_status: '', profession: '' })

const options = useQuery('ob_revops.sales.partners.get_options', () => ({}))
// Sales Users read partners; making one takes Sales Partner create (managers).
const canCreate = computed(() => Boolean(options.data?.can_create))
const partners = useQuery('ob_revops.sales.partners.get_partners', () => ({}))
const partnerLeads = useQuery('ob_revops.sales.partners.get_partner_leads', () => ({}))

const matches = (text) => !search.value || (text || '').toLowerCase().includes(search.value.toLowerCase())

const partnerColumns = computed(() => [
	{ label: 'Partner', key: 'partner_name', width: '14rem' },
	{ label: 'Status', key: 'partner_status', width: '8rem' },
	{ label: 'Category', key: 'partner_category', width: '9rem' },
	{ label: 'Profession', key: 'profession', width: '10rem' },
	{ label: 'Payout', key: 'payout', width: '12rem' },
	{ label: 'Leads', key: 'leads', width: '6rem', align: 'right' },
	{ label: 'Deals', key: 'deals', width: '6rem', align: 'right' },
	{ label: 'Won', key: 'won', width: '5rem', align: 'right' },
	{ label: 'Won value', key: 'won_value_label', width: '9rem', align: 'right' },
	...(options.data?.sees_money ? [{ label: 'Commission', key: 'commission_label', width: '9rem', align: 'right' }] : []),
])

const partnerRows = computed(() =>
	(partners.data || [])
		.filter((row) => Object.entries(filters).every(([key, value]) => !value || row[key] === value))
		.filter((row) => matches(`${row.partner_name} ${row.profession || ''}`))
		.map((row) => ({
			...row,
			payout: row.payout_basis || 'Settings default',
			leads: number(row.leads),
			deals: number(row.deals),
			won: number(row.won),
			won_value_label: money(row.won_value),
			commission_label: money(row.commission),
		})),
)
const leadRows = computed(() => (partnerLeads.data || []).filter((row) => matches(`${row.lead_name} ${row.organization || ''}`)))

const countLabel = computed(() => (tab.value === 'Partners' ? `${partnerRows.value.length} partners` : `${leadRows.value.length} partner leads`))
const emptyLabel = computed(() =>
	tab.value === 'Partners' ? __('No partners yet. Make one from the Partner leads tab, or Create.') : __('No partner leads waiting.'),
)

const making = ref('')
const makeError = ref('')

async function makePartner(lead) {
	making.value = lead
	makeError.value = ''
	try {
		const name = await call('ob_revops.sales.partners.make_partner', { lead })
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
