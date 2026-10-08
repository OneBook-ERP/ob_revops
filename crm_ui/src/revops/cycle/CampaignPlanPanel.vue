<template>
	<div class="flex flex-col gap-5 text-base">
		<p v-if="state.error" class="rounded-md bg-surface-red-1 p-3 text-ink-red-4">{{ state.error.message }}</p>
		<p v-else-if="!plan" class="text-ink-gray-5">Loading…</p>
		<template v-else>
			<ul v-if="plan.alerts.length" class="flex flex-col gap-1" aria-label="Alerts">
				<li v-for="alert in plan.alerts" :key="alert" class="rounded-md bg-surface-red-1 px-3 py-2 text-sm text-ink-red-4">
					{{ alert }}
				</li>
			</ul>

			<section aria-labelledby="plan-numbers">
				<h3 id="plan-numbers" class="mb-2 text-sm font-semibold text-ink-gray-8">Numbers against targets</h3>
				<div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
					<div v-for="tile in tiles" :key="tile.label" class="rounded-md border border-outline-gray-2 p-3">
						<div class="text-sm text-ink-gray-5">{{ tile.label }}</div>
						<div class="text-lg font-semibold tabular-nums text-ink-gray-9">{{ tile.value }}</div>
						<div v-if="tile.target" class="text-sm tabular-nums text-ink-gray-5">target {{ tile.target }}</div>
					</div>
				</div>
			</section>

			<section v-if="plan.can_see_money" aria-labelledby="plan-pacing">
				<div class="mb-2 flex items-center gap-2">
					<h3 id="plan-pacing" class="text-sm font-semibold text-ink-gray-8">Budget pacing</h3>
					<Badge :theme="PACE_THEME[pace.status] || 'gray'" :label="pace.status" />
				</div>
				<template v-if="pace.expected_to_date !== null">
					<div
						class="relative h-2 overflow-hidden rounded-full bg-surface-gray-2"
						role="meter"
						:aria-valuenow="pace.spend"
						:aria-valuemax="pace.budget"
						aria-label="Spend against budget"
					>
						<div class="absolute inset-y-0 left-0 bg-surface-gray-7" :style="{ width: pct(pace.spend) }" />
						<div class="absolute inset-y-0 w-0.5 bg-surface-red-5" :style="{ left: pct(pace.expected_to_date) }" title="Expected by today" />
					</div>
					<p class="mt-1 text-sm tabular-nums text-ink-gray-5">
						{{ money(pace.spend) }} spent of {{ money(pace.budget) }} · {{ money(pace.expected_to_date) }} expected by day
						{{ pace.days_elapsed }} of {{ pace.days_total }} · on course for {{ money(pace.projected) }}
					</p>
				</template>
			</section>

			<section aria-labelledby="plan-launch">
				<h3 id="plan-launch" class="mb-2 text-sm font-semibold text-ink-gray-8">
					Launch checklist
					<span class="font-normal tabular-nums text-ink-gray-5">{{ plan.launch.done }} / {{ plan.launch.total }}</span>
				</h3>
				<p v-if="!plan.launch.total" class="text-sm text-ink-gray-5">
					Made as tasks in the marketing project when the campaign goes Live.
				</p>
				<ul v-else class="flex flex-col gap-1">
					<li v-for="task in plan.launch.tasks" :key="task.name" class="flex items-center gap-2 text-sm">
						<span :class="['size-2 rounded-full', finished(task) ? 'bg-surface-green-5' : 'bg-surface-gray-4']" />
						<a :href="`/app/task/${task.name}`" target="_blank" :class="finished(task) ? 'text-ink-gray-5 line-through' : 'text-ink-gray-8'">
							{{ task.subject }}
						</a>
					</li>
				</ul>
			</section>

			<section aria-labelledby="plan-edit" class="flex flex-col gap-3">
				<h3 id="plan-edit" class="text-sm font-semibold text-ink-gray-8">Plan</h3>
				<div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
					<FormControl v-model="draft.target_leads" type="number" label="Target leads" :disabled="!plan.can_edit" />
					<FormControl v-model="draft.target_mqls" type="number" label="Target MQLs" :disabled="!plan.can_edit" />
					<FormControl
						v-if="plan.can_see_money"
						v-model="draft.target_cpl"
						type="number"
						label="Target cost per lead (₹)"
						:disabled="!plan.can_edit"
					/>
				</div>
				<FormControl v-model="draft.audience" type="textarea" label="Audience" :disabled="!plan.can_edit" />
				<div>
					<div class="mb-1.5 text-xs text-ink-gray-5">Brief</div>
					<TextEditorControl :value="draft.brief" :disabled="!plan.can_edit" @change="(v) => (draft.brief = v)" />
				</div>
				<div v-if="plan.can_edit" class="flex items-center gap-3">
					<Button variant="solid" label="Save plan" :loading="saving" @click="save" />
					<span v-if="saveError" class="text-sm text-ink-red-4">{{ saveError }}</span>
				</div>
			</section>
		</template>
	</div>
</template>

<script setup>
// The campaign plan: targets vs actuals, budget pacing, launch checklist, and the
// editable brief/audience/targets. Embeddable in any campaign page.
// Props: campaign — UTM Campaign name. Emits: saved(plan) after a successful save.
import { computed, reactive, ref, watch } from 'vue'
import { Badge, Button, FormControl } from 'frappe-ui'
import TextEditorControl from '@/components/Controls/TextEditorControl.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'
import { PACE_THEME, money, number } from './format'

const props = defineProps({ campaign: { type: String, required: true } })
const emit = defineEmits(['saved'])

const state = useQuery('ob_revops.cycle.plan.get_campaign_plan', () => ({ campaign: props.campaign }))
const plan = computed(() => state.data)
const pace = computed(() => plan.value?.pacing || {})
const draft = reactive({ brief: '', audience: '', target_leads: null, target_mqls: null, target_cpl: null })
const saving = ref(false)
const saveError = ref('')

watch(plan, (value) => {
	if (!value) return
	for (const key of Object.keys(draft)) draft[key] = value.campaign[key] ?? (key === 'brief' || key === 'audience' ? '' : null)
	// Campaigns made before the template existed start from it too.
	if (!draft.brief && value.can_edit) draft.brief = value.brief_template
})

const tiles = computed(() => {
	const m = plan.value.metrics
	const list = [
		{ label: 'Leads', value: number(m.leads), target: m.target_leads ? number(m.target_leads) : null },
		{ label: 'MQLs', value: number(m.mqls), target: m.target_mqls ? number(m.target_mqls) : null },
	]
	if (plan.value.can_see_money) {
		list.push(
			{ label: 'Cost per lead', value: money(m.cpl), target: m.target_cpl ? money(m.target_cpl) : null },
			{ label: 'Cost per MQL', value: money(m.cost_per_mql) },
		)
	} else {
		list.push({ label: 'SQLs', value: number(m.sqls) })
	}
	return list
})

function pct(amount) {
	const budget = pace.value.budget || 1
	return `${Math.min(100, (100 * (amount || 0)) / budget)}%`
}

function finished(task) {
	return task.status === 'Completed' || task.status === 'Cancelled'
}

async function save() {
	saving.value = true
	saveError.value = ''
	const values = { ...draft }
	if (!plan.value.can_see_money) delete values.target_cpl
	try {
		state.data = await call('ob_revops.cycle.plan.save_campaign_plan', { campaign: props.campaign, values })
		emit('saved', state.data)
	} catch (error) {
		saveError.value = error.message
	} finally {
		saving.value = false
	}
}
</script>
