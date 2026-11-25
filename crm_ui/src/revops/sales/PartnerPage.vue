<template>
	<LayoutHeader>
		<template #left-header>
			<Breadcrumbs :items="breadcrumbs" />
		</template>
		<template #right-header>
			<Dropdown v-if="doc.name" :options="statusOptions" placement="right">
				<template #default="{ open }">
					<Button :label="doc.partner_status || __('Onboarding')" :iconRight="open ? LucideChevronUp : LucideChevronDown">
						<template #prefix><IndicatorIcon :class="STATUS_COLOR[doc.partner_status || 'Onboarding']" /></template>
					</Button>
				</template>
			</Dropdown>
			<Button v-if="doc.crm_lead" :label="__('Partner lead')" @click="router.push({ name: 'Lead', params: { leadId: doc.crm_lead } })" />
		</template>
	</LayoutHeader>

	<div v-if="doc.name" class="flex h-full overflow-hidden">
		<Tabs
			v-model="activeTab"
			:tabs="tabs"
			class="flex flex-1 flex-col overflow-hidden [&_[role='tab']]:px-1 [&_[role='tab']]:shrink-0 [&_[role='tablist']]:px-5 [&_[role='tablist']::-webkit-scrollbar]:h-0 [&_[role='tablist']]:min-h-[45px] [&_[role='tablist']]:gap-[22px] [&>[role='tabpanel']:not([hidden])]:flex [&>[role='tabpanel']:not([hidden])]:grow [&>[data-slot=tab-list]]:overflow-x-auto [&_[data-slot=tab-indicator]]:translate-y-0 [&>[data-slot=tab-panel]]:min-h-0 [&>[data-slot=tab-panel]]:flex-col [&>[data-slot=tab-panel]]:overflow-auto"
		>
			<template #tab-panel="{ tab }">
				<div v-if="tab.name === 'Deals' || tab.name === 'Leads'" class="flex w-full flex-col overflow-hidden">
					<div class="flex h-14 items-center justify-between px-5 text-lg font-medium text-ink-gray-9">
						{{ tab.name === 'Deals' ? __('Deals they brought') : __('Leads they referred') }}
					</div>
					<ListView
						v-if="records(tab.name).length"
						class="flex-1"
						:columns="tab.name === 'Deals' ? dealColumns : LEAD_COLUMNS"
						:rows="records(tab.name)"
						:options="{ getRowRoute: rowRoute(tab.name), selectable: false, showTooltip: true }"
						row-key="name"
					/>
					<div v-else class="flex flex-1 flex-col items-center justify-center gap-2 text-ink-gray-4">
						<component :is="tab.iconLeft" class="h-10 w-10" />
						<p>{{ tab.name === 'Deals' ? __('No deals yet') : __('No leads yet. Set Referral Partner on a lead to credit them.') }}</p>
					</div>
				</div>
				<Activities
					v-else
					v-model:activeTab="activeTab"
					v-model:reload="reloadActivities"
					doctype="CRM Lead"
					:docname="doc.crm_lead"
					:tabs="activityTabs"
				/>
			</template>
		</Tabs>

		<Resizer class="flex flex-col justify-between border-l" side="right">
			<div class="flex h-[45px] cursor-copy items-center border-b px-5 py-2.5 text-lg-medium text-ink-gray-9" @click="copy(name)">{{ name }}</div>
			<div class="flex items-center justify-start gap-5 border-b p-5">
				<Avatar size="3xl" class="size-12" :label="doc.partner_name" />
				<div class="flex flex-col gap-2.5 truncate">
					<Tooltip :text="doc.partner_name"><div class="truncate text-3xl-medium text-ink-gray-9">{{ doc.partner_name }}</div></Tooltip>
					<div class="flex gap-1.5">
						<Button :tooltip="__('Send an Email')" :icon="LucideMail" @click="doc.partner_email ? openUrl(`mailto:${doc.partner_email}`) : toast.error(__('Set an email first'))" />
						<Button :tooltip="__('Make a Call')" :icon="LucidePhone" @click="doc.partner_mobile ? openUrl(`tel:${doc.partner_mobile}`) : toast.error(__('Set a mobile first'))" />
						<Button :tooltip="__('Go to Website')" :icon="LucideLink" @click="doc.partner_website ? openUrl(doc.partner_website) : toast.error(__('Set a website first'))" />
					</div>
				</div>
			</div>
			<div class="grid grid-cols-2 gap-px border-b bg-outline-gray-1">
				<div v-for="t in tiles" :key="t.label" class="bg-surface-white px-5 py-3">
					<div class="text-xs text-ink-gray-5">{{ t.label }}</div>
					<div class="text-base font-semibold tabular-nums text-ink-gray-9">{{ t.value }}</div>
				</div>
			</div>
			<div v-if="sections.data" class="flex flex-1 flex-col justify-between overflow-hidden">
				<SidePanelLayout :sections="sections.data" doctype="Sales Partner" :docname="name" @reload="sections.reload" @afterFieldChange="afterChange" />
			</div>
		</Resizer>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Avatar, Breadcrumbs, Button, createResource, Dropdown, Tabs, Tooltip, toast } from 'frappe-ui'
import LucideChevronDown from '~icons/lucide/chevron-down'
import LucideChevronUp from '~icons/lucide/chevron-up'
import LucideLink from '~icons/lucide/link'
import LucideMail from '~icons/lucide/mail'
import LucidePhone from '~icons/lucide/phone'
import { ListView } from '@/revops/compat'
import LayoutHeader from '@/components/LayoutHeader.vue'
import Resizer from '@/components/Resizer.vue'
import SidePanelLayout from '@/components/SidePanelLayout.vue'
import Activities from '@/components/Activities/Activities.vue'
import IndicatorIcon from '@/components/Icons/IndicatorIcon.vue'
import ActivityIcon from '@/components/Icons/ActivityIcon.vue'
import EmailIcon from '@/components/Icons/EmailIcon.vue'
import CommentIcon from '@/components/Icons/CommentIcon.vue'
import PhoneIcon from '@/components/Icons/PhoneIcon.vue'
import TaskIcon from '@/components/Icons/TaskIcon.vue'
import NoteIcon from '@/components/Icons/NoteIcon.vue'
import WhatsAppIcon from '@/components/Icons/WhatsAppIcon.vue'
import DealsIcon from '@/components/Icons/DealsIcon.vue'
import LeadsIcon from '@/components/Icons/LeadsIcon.vue'
import { whatsappEnabled } from '@/composables/whatsapp'
import { useDocument } from '@/data/document'
import { call } from '../api'
import { useQuery } from '../useQuery'
import { date, money, number } from '../marketing/format'
import { STATUS_COLOR } from './partnerStatus'

const props = defineProps({ name: { type: String, required: true }, options: { type: Object, default: null } })
const emit = defineEmits(['changed'])
const router = useRouter()

const { document } = useDocument('Sales Partner', props.name)
const doc = computed(() => document.doc || {})
const detail = useQuery('ob_revops.sales.partners.get_partner', () => ({ name: props.name }))
const sections = createResource({
	url: 'crm.fcrm.doctype.crm_fields_layout.crm_fields_layout.get_sidepanel_sections',
	cache: ['sidePanelSections', 'Sales Partner'],
	params: { doctype: 'Sales Partner' },
	auto: true,
})

const breadcrumbs = computed(() => [
	{ label: __('Partners'), route: { name: 'Partners' } },
	{ label: doc.value.partner_name || props.name, route: { name: 'Partners', params: { partner: props.name } } },
])

// frappe-ui's Tabs selects by `value` and shows a label only beside `iconLeft`
// (`icon` alone is an icon-only tab). Activities picks its view by matching
// `value`, then reads `name`, so names stay CRM's.
const ACTIVITY_TABS = [
	{ name: 'Activity', value: 'activity', label: __('Activity'), iconLeft: ActivityIcon },
	{ name: 'Emails', value: 'emails', label: __('Emails'), iconLeft: EmailIcon },
	{ name: 'Comments', value: 'comments', label: __('Comments'), iconLeft: CommentIcon },
	{ name: 'Calls', value: 'calls', label: __('Calls'), iconLeft: PhoneIcon },
	{ name: 'Tasks', value: 'tasks', label: __('Tasks'), iconLeft: TaskIcon },
	{ name: 'Notes', value: 'notes', label: __('Notes'), iconLeft: NoteIcon },
	{ name: 'WhatsApp', value: 'whatsapp', label: __('WhatsApp'), iconLeft: WhatsAppIcon, condition: () => whatsappEnabled.value },
]
const RECORD_TABS = [
	{ name: 'Deals', value: 'deals', label: __('Deals'), iconLeft: DealsIcon },
	{ name: 'Leads', value: 'leads', label: __('Leads'), iconLeft: LeadsIcon },
]
// The partner's notes, tasks, calls and chats live on their partner lead.
const activityTabs = computed(() => (doc.value.crm_lead ? ACTIVITY_TABS.filter((t) => !t.condition || t.condition()) : []))
const tabs = computed(() => [...RECORD_TABS, ...activityTabs.value])
const activeTab = ref('deals')
const reloadActivities = ref(false)

const LEAD_COLUMNS = [
	{ label: 'Lead', key: 'lead_name', width: '14rem' },
	{ label: 'Organisation', key: 'organization', width: '14rem' },
	{ label: 'Stage', key: 'status', width: '10rem' },
	{ label: 'Owner', key: 'lead_owner', width: '14rem' },
	{ label: 'Created', key: 'created', width: '9rem' },
]
const dealColumns = computed(() => [
	{ label: 'Organisation', key: 'organization', width: '14rem' },
	{ label: 'Stage', key: 'status', width: '10rem' },
	{ label: 'First-year value', key: 'value', width: '10rem', align: 'right' },
	...(detail.data?.sees_money ? [{ label: 'Commission', key: 'commission', width: '9rem', align: 'right' }] : []),
	{ label: 'Owner', key: 'deal_owner', width: '14rem' },
])

function records(kind) {
	if (kind === 'Deals') return (detail.data?.deals || []).map((d) => ({ ...d, value: money(d.deal_value), commission: money(d.commission_amount) }))
	return (detail.data?.leads || []).map((l) => ({ ...l, created: date(l.creation) }))
}
const rowRoute = (kind) => (row) => (kind === 'Deals' ? { name: 'Deal', params: { dealId: row.name } } : { name: 'Lead', params: { leadId: row.name } })

const tiles = computed(() => {
	const deals = detail.data?.deals || []
	const won = deals.filter((d) => d.status === 'Won')
	return [
		{ label: __('Leads referred'), value: number(detail.data?.leads.length || 0) },
		{ label: __('Deals'), value: number(deals.length) },
		{ label: __('Won value'), value: money(won.reduce((sum, d) => sum + (d.deal_value || 0), 0)) },
		...(detail.data?.sees_money ? [{ label: __('Commission'), value: money(won.reduce((sum, d) => sum + (d.commission_amount || 0), 0)) }] : [{ label: __('Won'), value: number(won.length) }]),
	]
})

const statusOptions = computed(() =>
	(props.options?.statuses || ['Onboarding', 'Active', 'Paused', 'Ended']).map((status) => ({
		label: __(status),
		onClick: () => setStatus(status),
	})),
)

async function setStatus(status) {
	await call('ob_revops.sales.partners.save_partner', { name: props.name, values: { partner_status: status } })
	afterChange()
}

function afterChange() {
	document.reload()
	detail.reload()
	emit('changed')
}

function openUrl(url) {
	window.open(url, '_blank')
}

function copy(text) {
	navigator.clipboard.writeText(text).then(() => toast.success(__('Copied')))
}
</script>
