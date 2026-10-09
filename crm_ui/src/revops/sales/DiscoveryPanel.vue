<template>
	<Panel title="Discovery notes">
		<template #actions>
			<span v-if="unanswered.length" class="text-sm text-ink-orange-3">Still open: {{ unanswered.join(', ') }}</span>
			<span v-else class="text-sm text-ink-green-3">All questions answered</span>
		</template>
		<form class="flex flex-col gap-5" @submit.prevent="save">
			<fieldset class="grid gap-3 sm:grid-cols-2" :disabled="!canWrite">
				<FormControl v-model="form.meeting_on" type="datetime-local" label="Discovery meeting on" />
				<FormControl v-model="form.attendees" label="Who attended" />
			</fieldset>

			<fieldset class="grid gap-3 sm:grid-cols-3" :disabled="!canWrite">
				<legend class="mb-2 text-sm font-semibold text-ink-gray-7">Current system</legend>
				<FormControl v-model="form.current_system" type="select" label="System today" :options="SYSTEMS" />
				<FormControl v-model="form.users_count" type="number" label="Users who will log in" />
				<FormControl v-model="form.branches" type="number" label="Branches / plants / warehouses" />
				<FormControl v-model="form.current_system_notes" class="sm:col-span-3" type="textarea" label="What works and what doesn't" />
			</fieldset>

			<fieldset :disabled="!canWrite">
				<legend class="mb-2 text-sm font-semibold text-ink-gray-7">Modules needed</legend>
				<div class="grid grid-cols-2 gap-2 sm:grid-cols-3">
					<label v-for="[field, label] in MODULES" :key="field" class="flex items-center gap-2 text-base text-ink-gray-8">
						<input v-model="form[field]" type="checkbox" :true-value="1" :false-value="0" class="rounded border-outline-gray-3" />
						{{ label }}
					</label>
				</div>
				<FormControl v-model="form.other_modules" class="mt-3" label="Other modules or integrations" />
			</fieldset>

			<fieldset class="grid gap-3 sm:grid-cols-2" :disabled="!canWrite">
				<legend class="mb-2 text-sm font-semibold text-ink-gray-7">Pain</legend>
				<FormControl v-model="form.pain_points" type="textarea" label="Pain points, in their words" />
				<FormControl v-model="form.pain_impact" type="textarea" label="What the pain costs them" />
			</fieldset>

			<fieldset class="grid gap-3 sm:grid-cols-3" :disabled="!canWrite">
				<legend class="mb-2 text-sm font-semibold text-ink-gray-7">Timeline and budget</legend>
				<FormControl v-model="form.go_live_by" type="date" label="Wants to go live by" />
				<FormControl v-model="form.timeline_driver" label="Why then" />
				<FormControl v-model="form.decision_maker" label="Decision maker" />
				<FormControl v-model="form.budget_band" type="select" label="Implementation budget" :options="BUDGETS" />
				<FormControl v-model="form.budget_notes" label="Budget notes" />
				<FormControl v-model="form.next_step" label="Agreed next step" />
			</fieldset>

			<div v-if="canWrite" class="flex items-center justify-end gap-3">
				<span class="text-sm text-ink-gray-5">Answering every question moves a Meeting to Book deal to Discovery Done.</span>
				<Button type="submit" variant="solid" label="Save notes" :loading="running === 'save'" />
			</div>
		</form>
	</Panel>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { Button, FormControl } from 'frappe-ui'
import Panel from '@/revops/sales/Panel.vue'
import { useAction } from '@/revops/sales/useAction'

const props = defineProps({
	deal: { type: String, required: true },
	initial: { type: Object, required: true },
	canWrite: { type: Boolean, default: false },
})
const emit = defineEmits(['changed'])

const SYSTEMS = ['', 'Tally', 'Excel / Paper', 'Busy', 'Marg', 'Zoho', 'Odoo', 'SAP Business One', 'Other ERP', 'Custom Software', 'None']
const BUDGETS = ['', 'Under ₹2L', '₹2L – ₹5L', '₹5L – ₹10L', 'Above ₹10L', 'Not Shared']
const MODULES = [
	['mod_accounting', 'Accounting'],
	['mod_selling', 'Selling'],
	['mod_buying', 'Buying'],
	['mod_stock', 'Stock / Inventory'],
	['mod_manufacturing', 'Manufacturing'],
	['mod_quality', 'Quality'],
	['mod_hr_payroll', 'HR & Payroll'],
	['mod_projects', 'Projects'],
	['mod_gst', 'GST / E-invoice'],
	['mod_crm', 'CRM'],
]
const FIELDS = [
	'meeting_on', 'attendees', 'current_system', 'current_system_notes', 'users_count', 'branches',
	'other_modules', 'pain_points', 'pain_impact', 'go_live_by', 'timeline_driver', 'decision_maker',
	'budget_band', 'budget_notes', 'next_step', ...MODULES.map(([field]) => field),
]

const form = reactive(pick(props.initial))
const unanswered = ref(props.initial.unanswered || [])
const { running, run } = useAction()

function pick(source) {
	const values = Object.fromEntries(FIELDS.map((field) => [field, source[field] ?? '']))
	// datetime-local wants "YYYY-MM-DDTHH:MM"
	if (values.meeting_on) values.meeting_on = String(values.meeting_on).replace(' ', 'T').slice(0, 16)
	return values
}

async function save() {
	const values = { ...form, meeting_on: form.meeting_on ? form.meeting_on.replace('T', ' ') : null }
	const saved = await run('save', 'ob_revops.sales.discovery.save_discovery', { deal: props.deal, values }, 'Discovery notes saved')
	if (saved) {
		unanswered.value = saved.unanswered
		emit('changed')
	}
}
</script>
