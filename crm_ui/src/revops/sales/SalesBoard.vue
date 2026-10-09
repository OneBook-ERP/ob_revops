<template>
	<div class="flex flex-col overflow-hidden">
		<p v-if="state.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
			{{ state.error.message }}
		</p>

		<section v-if="leads.length" class="border-b border-outline-gray-2 px-5 py-3">
			<h2 class="text-base font-semibold text-ink-gray-8">
				Suggested: disqualify as Unresponsive
				<span class="ml-1 text-sm font-normal text-ink-gray-5">
					{{ leads.length }} lead{{ leads.length === 1 ? '' : 's' }} with {{ state.data.max_contact_attempts }}+ attempts and no reply
				</span>
			</h2>
			<ul class="mt-2 flex gap-2 overflow-x-auto pb-1">
				<li
					v-for="lead in leads"
					:key="lead.name"
					class="flex shrink-0 items-center gap-3 rounded-md border border-outline-gray-2 bg-surface-white px-3 py-2"
				>
					<button class="text-left" @click="router.push({ name: 'Lead', params: { leadId: lead.name } })">
						<div class="text-base font-medium text-ink-gray-8">{{ lead.organization || lead.lead_name || lead.name }}</div>
						<div class="text-sm text-ink-gray-5">{{ lead.contact_attempts }} attempts</div>
					</button>
					<Button size="sm" label="Disqualify" :loading="busy === lead.name" @click="disqualify(lead)" />
				</li>
			</ul>
		</section>

		<div v-if="state.loaded" class="flex min-h-0 flex-1 gap-3 overflow-x-auto p-4">
			<section
				v-for="stage in state.data.stages"
				:key="stage.status"
				class="flex w-72 shrink-0 flex-col rounded-lg bg-surface-gray-1"
				:aria-label="stage.status"
			>
				<header class="px-3 pb-2 pt-3">
					<div class="flex items-baseline justify-between gap-2">
						<h2 class="text-base font-semibold text-ink-gray-8">{{ stage.status }}</h2>
						<span class="text-sm tabular-nums text-ink-gray-5">{{ stage.count }} · {{ money(stage.value) }}</span>
					</div>
					<details v-if="stage.criteria.length" class="mt-1 text-sm text-ink-gray-5">
						<summary class="cursor-pointer select-none">Exit criteria</summary>
						<ul class="mt-1 list-disc pl-4">
							<li v-for="label in stage.criteria" :key="label">{{ label }}</li>
						</ul>
					</details>
				</header>
				<ul class="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-2 pb-3">
					<li v-if="!stage.deals.length" class="rounded-md border border-dashed border-outline-gray-2 px-3 py-4 text-center text-sm text-ink-gray-4">
						No deals
					</li>
					<li v-for="card in stage.deals" :key="card.name">
						<button
							class="w-full rounded-md border border-outline-gray-1 bg-surface-white p-3 text-left shadow-sm hover:border-outline-gray-3"
							@click="router.push({ name: 'Sales Cycle', params: { deal: card.name } })"
						>
							<div class="flex items-start justify-between gap-2">
								<span class="text-base font-medium text-ink-gray-9">{{ card.organization || card.name }}</span>
								<Badge :theme="ageTheme(card.days_in_stage)" :label="daysLabel(card.days_in_stage)" />
							</div>
							<div class="mt-1 flex items-center gap-2 text-sm text-ink-gray-5">
								<span>{{ money(card.deal_value) }}</span>
								<span>·</span>
								<span>{{ card.criteria_met }}/{{ card.criteria_total }} criteria</span>
								<Badge
									v-if="card.discount_approval && card.discount_approval !== 'Not Needed'"
									:theme="APPROVAL_THEME[card.discount_approval]"
									:label="`Discount ${card.discount_approval.toLowerCase()}`"
								/>
							</div>
							<div v-if="card.next_action" class="mt-2 text-sm text-ink-gray-7">→ {{ card.next_action }}</div>
						</button>
					</li>
				</ul>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Badge, Button, toast } from 'frappe-ui'
import { call } from '@/revops/api'
import { useQuery } from '@/revops/useQuery'
import { APPROVAL_THEME, ageTheme, daysLabel, money } from '@/revops/sales/format'

const props = defineProps({ scope: { type: String, default: 'mine' } })
const router = useRouter()
const state = useQuery('ob_revops.sales.board.get_board', () => ({ scope: props.scope }))
const leads = computed(() => state.data?.unresponsive_leads || [])
const busy = ref(null)

async function disqualify(lead) {
	busy.value = lead.name
	try {
		await call('ob_revops.sales.cadence.disqualify_unresponsive', { lead: lead.name })
		toast.success('Disqualified as Unresponsive')
		state.reload()
	} catch (error) {
		toast.error(error.message)
	} finally {
		busy.value = null
	}
}
</script>
