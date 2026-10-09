<template>
	<Panel title="Proposal">
		<template #actions>
			<Badge v-if="deal.discount_approval" :theme="APPROVAL_THEME[deal.discount_approval]" :label="`Discount: ${deal.discount_approval}`" />
		</template>

		<dl class="grid grid-cols-3 gap-3">
			<div v-for="[field, label] in SPLIT" :key="field">
				<dt class="text-sm text-ink-gray-5">{{ label }}</dt>
				<dd class="font-medium text-ink-gray-8">{{ money(deal[field], { compact: false }) }}</dd>
			</div>
		</dl>

		<div v-if="view.can_write" class="mt-4 flex flex-wrap items-end gap-3">
			<FormControl v-model="discount" type="number" label="Discount %" class="w-28" />
			<Button variant="solid" :label="view.quotations.length ? 'Make a new proposal' : 'Make proposal'" :loading="running === 'make'" @click="make" />
			<span class="text-sm text-ink-gray-5">
				An ERPNext Quotation for the deal's customer: implementation fee, 12 months of hosting and the AMC.
				Discounts above {{ percent(view.approval.threshold) }} need a Sales Manager.
			</span>
		</div>

		<div v-if="deal.discount_approval && deal.discount_approval !== 'Not Needed'" class="mt-4 rounded-md bg-surface-gray-1 p-3">
			<div class="text-ink-gray-8">
				{{ percent(deal.proposal_discount) }} off list ·
				<span v-if="deal.discount_approval === 'Pending'">waiting for a Sales Manager. The deal can't move to Ready to Close until then.</span>
				<span v-else>{{ deal.discount_approval.toLowerCase() }} by {{ deal.discount_approved_by }} on {{ date(deal.discount_approved_on) }}</span>
			</div>
			<div v-if="view.approval.can_decide && deal.discount_approval !== 'Approved'" class="mt-2 flex gap-2">
				<Button theme="green" variant="solid" label="Approve discount" :loading="running === 'approve'" @click="decide(true)" />
				<Button v-if="deal.discount_approval === 'Pending'" theme="red" label="Reject" :loading="running === 'reject'" @click="decide(false)" />
			</div>
		</div>

		<ul v-if="view.quotations.length" class="mt-4 divide-y divide-outline-gray-1 border-t border-outline-gray-1">
			<li v-for="quote in view.quotations" :key="quote.name" class="flex items-center justify-between gap-3 py-2">
				<a :href="quote.url" target="_blank" class="font-medium text-ink-gray-8 underline-offset-2 hover:underline">{{ quote.name }}</a>
				<span class="text-sm text-ink-gray-5">{{ date(quote.transaction_date) }}</span>
				<span class="tabular-nums">{{ money(quote.grand_total, { compact: false }) }}</span>
				<Badge :label="quote.name === deal.proposal_quotation ? `${quote.status} · current` : quote.status" :theme="quote.docstatus === 1 ? 'green' : 'gray'" />
			</li>
		</ul>
		<p v-else class="mt-4 text-sm text-ink-gray-5">No proposal yet.</p>
	</Panel>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Badge, Button, FormControl } from 'frappe-ui'
import Panel from '@/revops/sales/Panel.vue'
import { useAction } from '@/revops/sales/useAction'
import { APPROVAL_THEME, date, money, percent } from '@/revops/sales/format'

const props = defineProps({ view: { type: Object, required: true } })
const emit = defineEmits(['changed'])
const deal = computed(() => props.view.deal)
const discount = ref(0)
const { running, run } = useAction(() => emit('changed'))

const SPLIT = [
	['implementation_fee', 'Implementation fee'],
	['hosting_mrr', 'Hosting MRR'],
	['support_amc', 'Support AMC / year'],
]

function make() {
	run('make', 'ob_revops.sales.proposal.create_proposal', { deal: deal.value.name, discount: Number(discount.value) || 0 }, 'Proposal made')
}

function decide(approve) {
	run(approve ? 'approve' : 'reject', 'ob_revops.sales.proposal.decide_discount', { deal: deal.value.name, approve: approve ? 1 : 0 }, approve ? 'Discount approved' : 'Discount rejected')
}
</script>
