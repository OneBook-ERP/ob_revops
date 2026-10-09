<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<span class="text-lg font-medium text-ink-gray-9">Nurture</span>
			</template>
			<template #right-header>
				<div class="flex gap-1" role="tablist" aria-label="Section">
					<Button v-for="t in TABS" :key="t" role="tab" :aria-selected="tab === t" :variant="tab === t ? 'subtle' : 'ghost'" :label="t" @click="tab = t" />
				</div>
				<Button variant="solid" :label="NEW_LABEL[tab]" @click="openNew" />
			</template>
		</LayoutHeader>

		<div class="min-h-0 flex-1 overflow-auto p-5">
			<p v-if="setup.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ setup.error.message }}</p>

			<template v-else-if="tab === 'Sequences'">
				<p class="mb-4 max-w-3xl text-base text-ink-gray-6">
					A lead entering the sequence's stage (with its offer, when one is set) joins it. Steps go out on their day; a reply by email or WhatsApp, or a move
					to another stage, stops it. WhatsApp steps become a task for the lead's owner while the site has no WhatsApp app.
				</p>
				<p v-if="setup.loaded && !data.sequences.length" class="rounded-md border border-dashed border-outline-gray-2 p-6 text-center text-ink-gray-5">No sequences yet.</p>
				<article v-for="s in data?.sequences || []" :key="s.name" class="mb-3 rounded-lg border border-outline-gray-2 p-4">
					<div class="flex flex-wrap items-center gap-3">
						<h2 class="text-base font-semibold text-ink-gray-9">{{ s.sequence_name }}</h2>
						<Badge :label="s.enabled ? 'On' : 'Off'" :theme="s.enabled ? 'green' : 'gray'" variant="subtle" />
						<span class="text-sm text-ink-gray-5">{{ s.lead_status }}{{ s.offer ? ` · ${s.offer}` : ' · any offer' }}</span>
						<span class="ml-auto text-sm tabular-nums text-ink-gray-6">{{ s.active }} active · {{ s.completed }} completed · {{ s.stopped }} stopped</span>
						<Button label="Edit" @click="editSequence(s)" />
					</div>
					<ol class="mt-3 flex flex-wrap gap-2">
						<li v-for="(step, i) in s.steps" :key="i" class="rounded border border-outline-gray-2 px-2 py-1 text-sm text-ink-gray-7">
							Day {{ step.day }} · {{ step.channel }} · {{ step.email_template || step.whatsapp_template || 'no template' }}
						</li>
					</ol>
				</article>
			</template>

			<template v-else-if="tab === 'Email templates'">
				<p class="mb-4 max-w-3xl text-base text-ink-gray-6">CRM's own email templates, tagged with the offer and stage they are written for. Jinja fields such as <code v-pre>{{ first_name }}</code> and <code v-pre>{{ offer }}</code> are filled per lead.</p>
				<SimpleTable :columns="EMAIL_COLUMNS" :rows="data?.email_templates || []" row-key="name" />
				<div class="mt-2 flex flex-wrap gap-2">
					<Button v-for="t in data?.email_templates || []" :key="t.name" variant="ghost" :label="`Edit ${t.name}`" @click="editEmail(t)" />
				</div>
			</template>

			<template v-else>
				<p class="mb-4 max-w-3xl text-base text-ink-gray-6">Follow-up messages for WhatsApp, by offer and stage.</p>
				<SimpleTable :columns="WA_COLUMNS" :rows="data?.whatsapp_templates || []" row-key="name" />
				<div class="mt-2 flex flex-wrap gap-2">
					<Button v-for="t in data?.whatsapp_templates || []" :key="t.name" variant="ghost" :label="`Edit ${t.name}`" @click="editWhatsApp(t)" />
				</div>
			</template>
		</div>

		<Dialog v-model:open="dialog.open" :title="dialog.title" size="2xl">
			<div v-if="dialog.kind === 'sequence'" class="grid gap-4 sm:grid-cols-2">
				<FormControl class="sm:col-span-2" label="Name" v-model="draft.sequence_name" :disabled="!!dialog.name" />
				<FormControl type="select" label="Lead stage" :options="options(data?.statuses)" v-model="draft.lead_status" />
				<FormControl type="select" label="Offer" :options="options(data?.offers, 'Any offer')" v-model="draft.offer" />
				<FormControl type="checkbox" label="Enabled" v-model="draft.enabled" />
				<fieldset class="sm:col-span-2">
					<legend class="mb-2 text-sm font-medium text-ink-gray-7">Steps</legend>
					<div v-for="(step, i) in draft.steps" :key="i" class="mb-2 grid grid-cols-[5rem_8rem_minmax(0,1fr)_auto] items-end gap-2">
						<FormControl type="number" label="Day" min="0" v-model="step.day" />
						<FormControl type="select" label="Channel" :options="['Email', 'WhatsApp']" v-model="step.channel" />
						<FormControl v-if="step.channel === 'Email'" type="select" label="Email template" :options="options((data?.email_templates || []).map((t) => t.name), 'Pick')" v-model="step.email_template" />
						<FormControl v-else type="select" label="WhatsApp template" :options="options((data?.whatsapp_templates || []).map((t) => t.name), 'Pick')" v-model="step.whatsapp_template" />
						<Button variant="ghost" label="Remove" :aria-label="`Remove step ${i + 1}`" @click="draft.steps.splice(i, 1)" />
					</div>
					<Button label="Add step" @click="draft.steps.push({ day: lastDay() + 3, channel: 'Email', email_template: '', whatsapp_template: '' })" />
				</fieldset>
			</div>
			<div v-else-if="dialog.kind === 'email'" class="grid gap-4 sm:grid-cols-2">
				<FormControl class="sm:col-span-2" label="Name" v-model="draft.name" :disabled="!!dialog.name" />
				<FormControl type="select" label="Offer" :options="options(data?.offers, 'Any offer')" v-model="draft.offer" />
				<FormControl type="select" label="Lead stage" :options="options(data?.statuses, 'Any stage')" v-model="draft.lead_status" />
				<FormControl class="sm:col-span-2" label="Subject" v-model="draft.subject" />
				<FormControl class="sm:col-span-2" type="textarea" label="Body" :rows="8" v-model="draft.response" />
			</div>
			<div v-else class="grid gap-4 sm:grid-cols-2">
				<FormControl class="sm:col-span-2" label="Name" v-model="draft.template_name" :disabled="!!dialog.name" />
				<FormControl type="select" label="Offer" :options="options(data?.offers, 'Any offer')" v-model="draft.offer" />
				<FormControl type="select" label="Lead stage" :options="options(data?.statuses, 'Any stage')" v-model="draft.lead_status" />
				<FormControl class="sm:col-span-2" type="textarea" label="Message" :rows="5" v-model="draft.message" />
			</div>
			<p v-if="saveError" class="mt-3 text-sm text-ink-red-4" role="alert">{{ saveError }}</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button label="Cancel" @click="dialog.open = false" />
					<Button variant="solid" label="Save" :loading="saving" @click="save" />
				</div>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { Badge, Button, Dialog, FormControl } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { call, get } from '../api'
import { useQuery } from '../useQuery'
import SimpleTable from './SimpleTable.vue'
import { options } from './format'

const TABS = ['Sequences', 'Email templates', 'WhatsApp templates']
const NEW_LABEL = { Sequences: 'New sequence', 'Email templates': 'New email template', 'WhatsApp templates': 'New WhatsApp template' }
const EMAIL_COLUMNS = [
	{ key: 'name', label: 'Template' },
	{ key: 'subject', label: 'Subject' },
	{ key: 'offer', label: 'Offer' },
	{ key: 'lead_status', label: 'Stage' },
]
const WA_COLUMNS = [
	{ key: 'name', label: 'Template' },
	{ key: 'message', label: 'Message' },
	{ key: 'offer', label: 'Offer' },
	{ key: 'lead_status', label: 'Stage' },
]

const tab = ref('Sequences')
const setup = useQuery('ob_revops.marketing.nurture.get_setup', () => ({}))
const data = computed(() => setup.data)

const dialog = reactive({ open: false, kind: 'sequence', name: null, title: '' })
const draft = ref({})
const saving = ref(false)
const saveError = ref('')

function show(kind, name, title, values) {
	Object.assign(dialog, { open: true, kind, name, title })
	draft.value = values
	saveError.value = ''
}

function openNew() {
	if (tab.value === 'Sequences') show('sequence', null, 'New sequence', { sequence_name: '', lead_status: 'Nurture', offer: '', enabled: true, steps: [{ day: 0, channel: 'Email', email_template: '', whatsapp_template: '' }] })
	else if (tab.value === 'Email templates') show('email', null, 'New email template', { name: '', subject: '', response: '', offer: '', lead_status: 'Nurture' })
	else show('whatsapp', null, 'New WhatsApp template', { template_name: '', message: '', offer: '', lead_status: 'Nurture' })
}

function editSequence(s) {
	show('sequence', s.name, s.sequence_name, { ...s, enabled: !!s.enabled, offer: s.offer || '', steps: s.steps.map((st) => ({ ...st, email_template: st.email_template || '', whatsapp_template: st.whatsapp_template || '' })) })
}

async function editEmail(t) {
	// The list carries no body; fetch the template itself.
	const doc = await get('frappe.client.get', { doctype: 'Email Template', name: t.name })
	show('email', t.name, t.name, { name: t.name, subject: doc?.subject || '', response: doc?.response || '', offer: t.offer || '', lead_status: t.lead_status || '' })
}

function editWhatsApp(t) {
	show('whatsapp', t.name, t.name, { template_name: t.name, message: t.message, offer: t.offer || '', lead_status: t.lead_status || '' })
}

function lastDay() {
	return Math.max(0, ...draft.value.steps.map((s) => Number(s.day) || 0))
}

const METHODS = { sequence: 'save_sequence', email: 'save_email_template', whatsapp: 'save_whatsapp_template' }

async function save() {
	saving.value = true
	saveError.value = ''
	const values = { ...draft.value }
	if (dialog.kind === 'sequence') {
		values.enabled = values.enabled ? 1 : 0
		values.steps = values.steps.map((s) => ({ ...s, day: Number(s.day) || 0 }))
	}
	try {
		await call(`ob_revops.marketing.nurture.${METHODS[dialog.kind]}`, { values, name: dialog.name })
		dialog.open = false
		setup.reload()
	} catch (e) {
		saveError.value = e.message
	} finally {
		saving.value = false
	}
}
</script>
