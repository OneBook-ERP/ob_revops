<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Marketing Cycle</span>
					<span class="text-sm text-ink-gray-5">Plan → Launch → Capture → Qualify → Nurture → Hand-off → Measure → Optimise</span>
				</div>
			</template>
			<template #right-header>
				<div class="flex gap-1" role="tablist">
					<Button
						v-for="tab in TABS"
						:key="tab.key"
						role="tab"
						:aria-selected="view === tab.key"
						:variant="view === tab.key ? 'subtle' : 'ghost'"
						:label="tabLabel(tab)"
						@click="view = tab.key"
					/>
				</div>
				<Button label="Refresh" @click="reloadAll" />
			</template>
		</LayoutHeader>

		<div class="min-h-0 flex-1 overflow-auto p-5">
			<template v-if="view === 'campaigns'">
				<p v-if="board.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ board.error.message }}</p>
				<p v-else-if="board.loaded && !campaigns.length" class="rounded-md border border-dashed border-outline-gray-2 p-6 text-center text-ink-gray-5">
					No campaigns in play. Campaigns marked Done leave this board.
				</p>
				<table v-else class="w-full min-w-[64rem] border-separate border-spacing-0 text-sm">
					<thead>
						<tr>
							<th class="sticky left-0 z-10 border-b border-outline-gray-2 bg-surface-white px-3 py-2 text-left font-medium text-ink-gray-5">Campaign</th>
							<th v-for="stage in STAGES" :key="stage.key" class="border-b border-outline-gray-2 px-3 py-2 text-left font-medium text-ink-gray-5">
								{{ stage.label }}
							</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="row in campaigns" :key="row.campaign" class="cursor-pointer hover:bg-surface-gray-1" @click="openCampaign(row.campaign)">
							<td class="sticky left-0 z-10 border-b border-outline-gray-1 bg-surface-white px-3 py-2 align-top">
								<div class="font-medium text-ink-gray-9">{{ row.campaign }}</div>
								<div class="mt-0.5 flex items-center gap-1.5 text-ink-gray-5">
									<Badge v-if="row.campaign_status" :label="row.campaign_status" theme="gray" />
									<span>at {{ row.stage }}</span>
								</div>
							</td>
							<td
								v-for="stage in STAGES"
								:key="stage.key"
								:class="['border-b border-outline-gray-1 px-3 py-2 align-top', stage.label === row.stage ? 'bg-surface-blue-1' : '']"
							>
								<div class="flex items-start gap-1.5">
									<span :class="['mt-1 size-2 shrink-0 rounded-full', STATE_DOT[row.stages[stage.key].state]]" :title="row.stages[stage.key].state" />
									<span class="tabular-nums text-ink-gray-8">{{ stage.summary(row) }}</span>
								</div>
							</td>
						</tr>
					</tbody>
				</table>
			</template>

			<LeadQueue
				v-else-if="view === 'handoff'"
				:state="handoff"
				empty="No MQL is waiting for its first contact."
				:columns="HANDOFF_COLUMNS"
				:rows="handoff.data || []"
				@open="openLead"
			/>

			<template v-else>
				<h2 class="mb-2 text-base font-semibold text-ink-gray-8">Back in the owner's day</h2>
				<p class="mb-3 text-sm text-ink-gray-5">Open leads nobody has touched for a while; their revisit date is set to today.</p>
				<LeadQueue :state="nurture" empty="Nothing has gone quiet." :columns="NURTURE_COLUMNS" :rows="nurture.data?.reengage || []" @open="openLead" />
				<h2 class="mb-2 mt-6 text-base font-semibold text-ink-gray-8">Nurture past its revisit date</h2>
				<LeadQueue :state="nurture" empty="No Nurture lead is overdue." :columns="NURTURE_COLUMNS" :rows="nurture.data?.overdue_nurture || []" @open="openLead" />
			</template>
		</div>

		<Dialog v-model:open="campaignOpen" size="3xl" :title="selectedCampaign">
			<template #default>
				<CampaignPlanPanel v-if="selectedCampaign" :campaign="selectedCampaign" @saved="board.reload()" />
			</template>
		</Dialog>

		<Dialog v-model:open="leadOpen" :title="selectedLead?.lead_name || selectedLead?.name">
			<template #default>
				<MqlPanel v-if="selectedLead" :lead="selectedLead.name" />
				<RouterLink
					v-if="selectedLead"
					:to="{ name: 'Lead', params: { leadId: selectedLead.name } }"
					class="mt-4 inline-block text-sm text-ink-blue-link underline"
				>
					Open lead
				</RouterLink>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Badge, Button, Dialog } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { useQuery } from '../useQuery'
import CampaignPlanPanel from './CampaignPlanPanel.vue'
import LeadQueue from './LeadQueue.vue'
import MqlPanel from './MqlPanel.vue'
import { STATE_DOT, date, dateTime, money, number, ofTarget } from './format'

const TABS = [
	{ key: 'campaigns', label: 'Campaigns' },
	{ key: 'handoff', label: 'Hand-off' },
	{ key: 'nurture', label: 'Nurture' },
]

const STAGES = [
	{ key: 'plan', label: 'Plan', summary: (r) => (r.stages.plan.missing.length ? `Needs ${r.stages.plan.missing.join(', ')}` : 'Ready') },
	{ key: 'launch', label: 'Launch', summary: (r) => (r.stages.launch.total ? `${r.stages.launch.done} / ${r.stages.launch.total} tasks` : 'No checklist') },
	{ key: 'capture', label: 'Capture', summary: (r) => `${ofTarget(r.stages.capture.value, r.stages.capture.target)} leads` },
	{ key: 'qualify', label: 'Qualify', summary: (r) => `${ofTarget(r.stages.qualify.value, r.stages.qualify.target)} MQLs` },
	{ key: 'nurture', label: 'Nurture', summary: (r) => `${number(r.stages.nurture.value)} nurturing${r.stages.nurture.overdue ? ` · ${r.stages.nurture.overdue} overdue` : ''}` },
	{
		key: 'handoff',
		label: 'Hand-off',
		summary: (r) => {
			const h = r.stages.handoff
			return `${h.met} met · ${h.pending} pending · ${h.breached} breached`
		},
	},
	{
		key: 'measure',
		label: 'Measure',
		summary: (r) => {
			const m = r.stages.measure
			return m.cpl === null && m.spend === null ? `${m.sqls} SQLs` : `CPL ${money(m.cpl)} · per MQL ${money(m.cost_per_mql)} · ${m.sqls} SQLs`
		},
	},
	{
		key: 'optimise',
		label: 'Optimise',
		summary: (r) => {
			const o = r.stages.optimise
			const parts = [o.pace_pct !== null ? `${o.pacing} (${o.pace_pct}%)` : o.pacing]
			if (o.over_target_cpl) parts.push('CPL over target')
			return parts.join(' · ')
		},
	},
]

const HANDOFF_COLUMNS = [
	{ key: 'lead_name', label: 'Lead' },
	{ key: 'organization', label: 'Organisation' },
	{ key: 'lead_owner', label: 'Owner', format: (v) => v || 'No owner' },
	{ key: 'campaign', label: 'Campaign' },
	{ key: 'mql_on', label: 'MQL on', format: dateTime },
	{ key: 'handoff_due_on', label: 'Due by', format: dateTime },
	{ key: 'handoff_sla', label: 'SLA', badge: true },
]

const NURTURE_COLUMNS = [
	{ key: 'lead_name', label: 'Lead' },
	{ key: 'lead_owner', label: 'Owner' },
	{ key: 'status', label: 'Stage' },
	{ key: 'revisit_on', label: 'Revisit on', format: date },
]

const view = ref('campaigns')
const board = useQuery('ob_revops.cycle.board.get_cycle_board', () => ({}))
const handoff = useQuery('ob_revops.cycle.handoff.get_handoff_queue', () => ({}))
const nurture = useQuery('ob_revops.cycle.nurture.get_nurture_queue', () => ({}))
const campaigns = computed(() => board.data?.campaigns || [])

const campaignOpen = ref(false)
const selectedCampaign = ref(null)
const leadOpen = ref(false)
const selectedLead = ref(null)

function tabLabel(tab) {
	if (tab.key === 'handoff' && handoff.data?.length) return `${tab.label} · ${handoff.data.length}`
	if (tab.key === 'nurture' && nurture.data) {
		const total = nurture.data.reengage.length + nurture.data.overdue_nurture.length
		if (total) return `${tab.label} · ${total}`
	}
	return tab.label
}

function openCampaign(name) {
	selectedCampaign.value = name
	campaignOpen.value = true
}

function openLead(row) {
	selectedLead.value = row
	leadOpen.value = true
}

function reloadAll() {
	board.reload()
	handoff.reload()
	nurture.reload()
}
</script>
