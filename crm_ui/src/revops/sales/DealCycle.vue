<template>
	<div class="overflow-y-auto">
		<p v-if="state.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
			{{ state.error.message }}
		</p>
		<div v-else-if="view" class="mx-auto flex max-w-6xl flex-col gap-4 p-5">
			<StageStepper :pipeline="view.pipeline" :status="view.deal.status" />

			<div class="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg bg-surface-gray-1 px-4 py-3 text-base">
				<div>
					<span class="text-ink-gray-5">In {{ view.deal.status }} for</span>
					<span class="ml-1 font-medium text-ink-gray-8">{{ daysLabel(view.days_in_stage) }}</span>
				</div>
				<div>
					<span class="text-ink-gray-5">First-year value</span>
					<span class="ml-1 font-medium text-ink-gray-8">{{ money(view.deal.deal_value) }}</span>
				</div>
				<div v-if="view.next_action" class="flex-1 text-right">
					<span class="text-ink-gray-5">Next:</span>
					<span class="ml-1 font-medium text-ink-gray-9">{{ view.next_action }}</span>
				</div>
			</div>

			<div class="grid gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
				<div class="flex flex-col gap-4">
					<StageChecklist :view="view" />
					<BookingPanel :deal="deal" />
				</div>
				<div class="flex flex-col gap-4">
					<DiscoveryPanel :deal="deal" :initial="view.discovery" :can-write="view.can_write" @changed="state.reload" />
					<ProposalPanel :view="view" @changed="state.reload" />
					<AfterSalePanel :view="view" @changed="state.reload" />
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { useQuery } from '@/revops/useQuery'
import { daysLabel, money } from '@/revops/sales/format'
import StageStepper from '@/revops/sales/StageStepper.vue'
import StageChecklist from '@/revops/sales/StageChecklist.vue'
import BookingPanel from '@/revops/sales/BookingPanel.vue'
import DiscoveryPanel from '@/revops/sales/DiscoveryPanel.vue'
import ProposalPanel from '@/revops/sales/ProposalPanel.vue'
import AfterSalePanel from '@/revops/sales/AfterSalePanel.vue'

const props = defineProps({ deal: { type: String, required: true } })
const state = useQuery('ob_revops.sales.deal_view.get_deal_cycle', () => ({ deal: props.deal }))
const view = computed(() => state.data)
</script>
