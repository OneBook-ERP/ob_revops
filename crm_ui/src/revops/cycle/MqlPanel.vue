<template>
	<div class="flex flex-col gap-4 text-base">
		<p v-if="state.error" class="rounded-md bg-surface-red-1 p-3 text-ink-red-4">{{ state.error.message }}</p>
		<template v-else-if="data">
			<div class="flex items-center gap-2">
				<Badge :theme="data.mql ? 'green' : 'gray'" :label="data.mql ? 'MQL' : 'Not MQL'" />
				<span class="text-ink-gray-7">{{ data.verdict }}</span>
			</div>

			<ul class="flex flex-col gap-2" aria-label="MQL checks">
				<li v-for="check in data.checks" :key="check.key" class="flex items-start gap-2">
					<span
						:class="['mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded-full text-xs', check.ok ? 'bg-surface-green-2 text-ink-green-3' : 'bg-surface-red-2 text-ink-red-4']"
						:aria-label="check.ok ? 'Passes' : 'Fails'"
					>{{ check.ok ? '✓' : '✗' }}</span>
					<div>
						<div class="text-ink-gray-8">{{ check.label }}</div>
						<div class="text-sm text-ink-gray-5">{{ check.detail }}</div>
					</div>
				</li>
			</ul>

			<div v-if="data.missing.length" class="rounded-md border border-outline-amber-2 bg-surface-amber-1 p-3">
				<div class="text-sm font-medium text-ink-amber-3">Missing data</div>
				<p class="text-sm text-ink-gray-7">
					Fill in {{ data.missing.map((m) => m.label).join(', ') }} so ICP fit and intent can be worked out.
				</p>
			</div>

			<dl v-if="data.handoff.sla" class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
				<dt class="text-ink-gray-5">Hand-off SLA</dt>
				<dd><Badge :theme="SLA_THEME[data.handoff.sla]" :label="data.handoff.sla" /></dd>
				<dt class="text-ink-gray-5">Due by</dt>
				<dd class="text-ink-gray-8">{{ dateTime(data.handoff.due_on) }}</dd>
				<dt class="text-ink-gray-5">Owned</dt>
				<dd class="text-ink-gray-8">{{ data.handoff.owner || 'No owner' }} · {{ dateTime(data.handoff.handed_off_on) }}</dd>
				<dt class="text-ink-gray-5">Contacted</dt>
				<dd class="text-ink-gray-8">{{ dateTime(data.handoff.contacted_on) }}</dd>
			</dl>
		</template>
		<p v-else class="text-ink-gray-5">Loading…</p>
	</div>
</template>

<script setup>
// Read-only: why a lead is or isn't an MQL, and its hand-off clock.
// Props: lead — CRM Lead name.
import { computed } from 'vue'
import { Badge } from 'frappe-ui'
import { useQuery } from '../useQuery'
import { SLA_THEME, dateTime } from './format'

const props = defineProps({ lead: { type: String, required: true } })

const state = useQuery('ob_revops.cycle.qualify.explain_mql', () => ({ lead: props.lead }))
const data = computed(() => state.data)
</script>
