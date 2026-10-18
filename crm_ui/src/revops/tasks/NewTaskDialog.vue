<template>
	<Dialog v-model:open="open" title="New task" size="xl">
		<form class="flex flex-col gap-4" @submit.prevent>
			<TabButtons v-model="form.for" :options="FOR_OPTIONS" />
			<FormControl v-model="form.subject" label="Task" placeholder="e.g. Write the launch post" />

			<div v-if="isProject" class="grid gap-3 sm:grid-cols-2">
				<div v-if="!newProject.open">
					<FormControl v-model="form.project" type="select" label="Project" :options="projectOptions" />
					<button type="button" class="mt-1 text-sm text-ink-gray-6 underline underline-offset-2" :disabled="!teams.length" @click="newProject.open = true">
						+ New project
					</button>
				</div>
				<div v-else class="flex flex-col gap-2 rounded border border-outline-gray-2 p-2">
					<FormControl v-model="newProject.name" label="New project" placeholder="e.g. Diwali campaign" />
					<FormControl v-model="newProject.team" type="select" label="Team" :options="asOptions(teams)" />
					<div class="flex gap-2">
						<Button size="sm" variant="solid" label="Create project" :disabled="!newProject.name.trim() || !newProject.team" :loading="newProject.saving" @click="createProject" />
						<Button size="sm" label="Cancel" @click="newProject.open = false" />
					</div>
				</div>
				<FormControl v-model="form.campaign" type="select" label="Campaign" :options="campaignOptions" />
				<FormControl v-model="form.task_type" type="select" label="Type" :options="typeOptions" />
				<FormControl v-model="form.assignee" type="select" label="Owner" :options="ownerOptions" />
				<FormControl v-model="form.exp_end_date" type="date" label="Due" />
				<FormControl v-model="form.repeat" type="select" label="Repeats" :options="repeatOptions" />
			</div>
			<p v-if="isProject && !projectOptions.length" class="text-sm text-ink-gray-5">
				No projects yet. In OB Projects, tick "Share outside OB Projects" on your team, or create a project here.
			</p>

			<div v-if="!isProject" class="grid gap-3 sm:grid-cols-2">
				<div>
					<label class="mb-1.5 block text-xs text-ink-gray-5">{{ form.for === 'CRM Lead' ? 'Lead' : 'Deal' }}</label>
					<Link :key="form.for" class="form-control" :doctype="form.for" :value="form.reference" @change="(value) => (form.reference = value)" />
				</div>
				<FormControl v-model="form.crm_type" type="select" label="Type" :options="crmTypeOptions" />
				<FormControl v-model="form.assignee" type="select" label="Owner" :options="ownerOptions" />
				<FormControl v-model="form.due" type="datetime-local" label="Due" />
			</div>

			<FormControl v-model="form.description" type="textarea" label="Notes" :rows="3" />
		</form>
		<template #actions>
			<div class="flex items-center justify-end gap-2">
				<Button label="Cancel" @click="open = false" />
				<Button variant="solid" label="Create task" :disabled="!canSubmit" :loading="saving" @click="submit" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Button, Dialog, FormControl, TabButtons, toast } from 'frappe-ui'
import Link from '@/components/Controls/Link.vue'
import { sessionStore } from '@/stores/session'
import { call, get } from '@/revops/api'
import { REPEATS, asOptions } from './options'

const FOR_OPTIONS = [
	{ label: 'Project', value: 'Project' },
	{ label: 'Lead', value: 'CRM Lead' },
	{ label: 'Deal', value: 'CRM Deal' },
]

const props = defineProps({
	campaign: { type: String, default: '' },
	defaultFor: { type: String, default: 'Project' },
})
const emit = defineEmits(['created'])
const open = defineModel('open', { type: Boolean, default: false })
const { user } = sessionStore()

const options = ref({})
const form = reactive({})
const newProject = reactive({ open: false, name: '', team: '', saving: false })
const saving = ref(false)

const isProject = computed(() => form.for === 'Project')
const projects = computed(() => options.value.projects || [])
const teams = computed(() => options.value.teams || [])
const owners = computed(() => options.value.owners || [])
const projectOptions = computed(() => asOptions(projects.value))
const campaignOptions = computed(() => asOptions(options.value.campaigns || [], 'No campaign'))
const typeOptions = computed(() => asOptions(options.value.task_types || [], 'No type'))
const crmTypeOptions = computed(() => asOptions(options.value.crm_task_types || [], 'No type'))
const ownerOptions = computed(() => asOptions(owners.value, 'Unassigned'))
const repeatOptions = asOptions(REPEATS, 'Does not repeat')
const canSubmit = computed(() => form.subject?.trim() && (isProject.value ? form.project : form.reference))

watch(open, async (isOpen) => {
	if (!isOpen) return
	reset()
	try {
		options.value = await get('ob_revops.tasks.marketing.get_task_options')
		form.project ||= projects.value[0]?.value || ''
		// Only someone on the team can own a task; default to the person creating it when they are.
		form.assignee = owners.value.some((o) => o.value === user) ? user : ''
	} catch (error) {
		toast.error(error.message)
	}
})

function reset() {
	Object.assign(newProject, { open: false, name: '', team: '', saving: false })
	Object.assign(form, {
		for: props.defaultFor,
		subject: '',
		project: '',
		campaign: props.campaign || '',
		task_type: '',
		repeat: '',
		exp_end_date: '',
		reference: '',
		crm_type: '',
		due: '',
		assignee: '',
		description: '',
	})
}

async function createProject() {
	newProject.saving = true
	try {
		const project = await call('ob_revops.tasks.projects.create_crm_project', { project_name: newProject.name.trim(), ob_team: newProject.team })
		options.value = { ...options.value, projects: [...projects.value, project] }
		form.project = project.value
		newProject.open = false
	} catch (error) {
		toast.error(error.message)
	} finally {
		newProject.saving = false
	}
}

function createProjectTask() {
	return call('ob_revops.tasks.marketing.create_task', {
		subject: form.subject.trim(),
		project: form.project,
		campaign: form.campaign || undefined,
		task_type: form.task_type || undefined,
		assignee: form.assignee || undefined,
		exp_end_date: form.exp_end_date || undefined,
		repeat: form.repeat || undefined,
		description: form.description || undefined,
	})
}

function createCrmTask() {
	return call('ob_revops.tasks.outcomes.create_next_step', {
		reference_doctype: form.for,
		reference_docname: form.reference,
		title: form.subject.trim(),
		task_type: form.crm_type || undefined,
		due_date: form.due ? form.due.replace('T', ' ') : undefined,
		assigned_to: form.assignee || undefined,
		description: form.description || undefined,
	})
}

async function submit() {
	saving.value = true
	try {
		await (isProject.value ? createProjectTask() : createCrmTask())
		toast.success(`Created · ${form.subject.trim()}`)
		emit('created')
		open.value = false
	} catch (error) {
		toast.error(error.message)
	} finally {
		saving.value = false
	}
}
</script>
