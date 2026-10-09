<template>
	<Panel :title="won ? 'Hand-off and hosting' : 'Partner and closing'">
		<template v-if="won">
			<dl class="grid gap-3 sm:grid-cols-3">
				<div>
					<dt class="text-sm text-ink-gray-5">Customer</dt>
					<dd class="font-medium text-ink-gray-8">
						<a v-if="deal.erpnext_customer" :href="`/app/customer/${encodeURIComponent(deal.erpnext_customer)}`" target="_blank" class="hover:underline">{{ deal.erpnext_customer }}</a>
						<span v-else>—</span>
					</dd>
				</div>
				<div>
					<dt class="text-sm text-ink-gray-5">Implementation project</dt>
					<dd class="font-medium text-ink-gray-8">
						<a v-if="view.project" :href="view.project.url" target="_blank" class="hover:underline">{{ view.project.project_name }}</a>
						<span v-else>—</span>
						<span v-if="view.project" class="ml-1 text-sm font-normal text-ink-gray-5">{{ view.project.delivery_stage }}</span>
					</dd>
				</div>
				<div>
					<dt class="text-sm text-ink-gray-5">Contract</dt>
					<dd class="font-medium text-ink-gray-8">
						<a v-if="view.contract" :href="view.contract.url" target="_blank" class="hover:underline">{{ view.contract.name }}</a>
						<span v-else>—</span>
						<Badge v-if="view.contract" class="ml-1" :theme="view.contract.is_signed ? 'green' : 'orange'" :label="view.contract.is_signed ? 'Signed' : 'Unsigned'" />
					</dd>
				</div>
			</dl>
			<p v-if="view.contract && !view.contract.is_signed" class="mt-2 text-sm text-ink-gray-5">
				E-sign isn't connected: get the agreement signed outside, then tick Signed on the contract.
			</p>
			<Button v-if="!view.project || !view.contract" class="mt-3" label="Run hand-off" :loading="running === 'handoff'" @click="run('handoff', 'ob_revops.sales.handoff.retry_hand_off', { deal: deal.name }, 'Handed off')" />

			<h3 class="mt-5 text-sm font-semibold text-ink-gray-7">Hosting</h3>
			<dl class="mt-2 grid gap-3 sm:grid-cols-4">
				<div><dt class="text-sm text-ink-gray-5">Started</dt><dd>{{ date(deal.hosting_start) }}</dd></div>
				<div><dt class="text-sm text-ink-gray-5">Renews</dt><dd>{{ date(deal.renewal_date) }}</dd></div>
				<div><dt class="text-sm text-ink-gray-5">MRR at win</dt><dd>{{ money(deal.mrr_at_win, { compact: false }) }}</dd></div>
				<div>
					<dt class="text-sm text-ink-gray-5">Status</dt>
					<dd><Badge :theme="deal.churned ? 'red' : 'green'" :label="deal.churned ? `Churned ${date(deal.churned_on)}` : 'Active'" /></dd>
				</div>
			</dl>
			<div v-if="view.can_write && !deal.churned" class="mt-3 flex flex-wrap items-end gap-2">
				<Button label="Mark renewed" :loading="running === 'renew'" @click="run('renew', 'ob_revops.sales.after_sale.mark_renewed', { deal: deal.name }, 'Renewal date moved one term on')" />
				<FormControl v-model="churnReason" placeholder="Why they left" class="w-56" />
				<Button theme="red" label="Mark churned" :disabled="!churnReason" :loading="running === 'churn'" @click="run('churn', 'ob_revops.sales.after_sale.mark_churned', { deal: deal.name, reason: churnReason }, 'Marked churned')" />
			</div>

			<h3 class="mt-5 text-sm font-semibold text-ink-gray-7">Expansion and retention</h3>
			<div v-if="view.retention" class="mt-2 flex flex-wrap gap-x-6 gap-y-1">
				<span>Starting MRR <b>{{ money(view.retention.starting_mrr, { compact: false }) }}</b></span>
				<span>Expansion <b>{{ money(view.retention.expansion_mrr, { compact: false }) }}</b></span>
				<span>Churned <b>{{ money(view.retention.churned_mrr, { compact: false }) }}</b></span>
				<span>NRR <b>{{ percent(view.retention.nrr) }}</b></span>
			</div>
			<Button class="mt-3" label="New upsell deal" :loading="running === 'expand'" @click="expand" />
		</template>

		<p v-else-if="lost" class="text-ink-gray-7">
			Lost<span v-if="deal.lost_reason"> ({{ deal.lost_reason }})</span>.
			<span v-if="deal.winback_task">A win-back task is booked for the owner.</span>
		</p>
		<p v-else class="text-sm text-ink-gray-5">
			When the deal is Won, the customer, the implementation project (from the template in Settings) and an unsigned contract are made, and hosting starts.
		</p>

		<h3 class="mt-5 text-sm font-semibold text-ink-gray-7">Partner and referral</h3>
		<dl class="mt-2 grid gap-3 sm:grid-cols-4">
			<div><dt class="text-sm text-ink-gray-5">Partner</dt><dd>{{ deal.referral_partner || '—' }}</dd></div>
			<div><dt class="text-sm text-ink-gray-5">Referred by</dt><dd>{{ deal.referred_by_customer || '—' }}</dd></div>
			<div><dt class="text-sm text-ink-gray-5">Commission</dt><dd>{{ percent(deal.commission_rate) }}</dd></div>
			<div><dt class="text-sm text-ink-gray-5">Commission due</dt><dd>{{ money(deal.commission_amount, { compact: false }) }}</dd></div>
		</dl>
		<p v-if="deal.expansion_of" class="mt-3 text-sm text-ink-gray-5">
			Upsell of
			<RouterLink class="text-ink-gray-8 hover:underline" :to="{ name: 'Sales Cycle', params: { deal: deal.expansion_of } }">{{ deal.expansion_of }}</RouterLink>
		</p>
	</Panel>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Badge, Button, FormControl } from 'frappe-ui'
import Panel from '@/revops/sales/Panel.vue'
import { useAction } from '@/revops/sales/useAction'
import { date, money, percent } from '@/revops/sales/format'

const props = defineProps({ view: { type: Object, required: true } })
const emit = defineEmits(['changed'])
const router = useRouter()
const deal = computed(() => props.view.deal)
const won = computed(() => deal.value.status === 'Won')
const lost = computed(() => deal.value.status === 'Lost')
const churnReason = ref('')
const { running, run } = useAction(() => emit('changed'))

async function expand() {
	const name = await run('expand', 'ob_revops.sales.after_sale.create_expansion', { deal: deal.value.name }, 'Upsell deal made')
	if (name) router.push({ name: 'Sales Cycle', params: { deal: name } })
}
</script>
