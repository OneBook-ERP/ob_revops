<template>
	<Dialog v-model:open="open" title="New marketing task" size="xl">
		<form class="flex flex-col gap-4" @submit.prevent>
			<FormControl v-model="form.subject" label="Task" placeholder="e.g. Write the launch post" />
			<div class="grid gap-3 sm:grid-cols-2">
				<FormControl v-model="form.project" type="select" label="Project" :options="projectOptions" />
				<FormControl v-model="form.campaign" type="select" label="Campaign" :options="campaignOptions" />
				<FormControl v-model="form.task_type" type="select" label="Type" :options="typeOptions" />
				<FormControl v-model="form.assignee" type="select" label="Owner" :options="ownerOptions" />
				<FormControl v-model="form.exp_end_date" type="date" label="Due" />
				<FormControl v-model="form.repeat" type="select" label="Repeats" :options="repeatOptions" />
			</div>
			<FormControl v-model="form.description" type="textarea" label="Notes" :rows="3" />
		</form>
		<template #actions>
			<div class="flex items-center justify-end gap-2">
				<Button label="Cancel" @click="open = false" />
				<Button variant="solid" label="Create task" :disabled="!form.subject.trim() || !form.project" :loading="saving" @click="submit" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Button, Dialog, FormControl, toast } from 'frappe-ui'
import { sessionStore } from '@/stores/session'
import { call } from '@/revops/api'
import { REPEATS, asOptions } from './options'

const props = defineProps({
	options: { type: Object, default: () => ({}) },
	campaign: { type: String, default: '' },
})
const emit = defineEmits(['created'])
const open = defineModel('open', { type: Boolean, default: false })
const { user } = sessionStore()

const form = reactive({})
const saving = ref(false)
const projectOptions = computed(() => asOptions(props.options?.projects || []))
const campaignOptions = computed(() => asOptions(props.options?.campaigns || [], 'No campaign'))
const typeOptions = computed(() => asOptions(props.options?.task_types || [], 'No type'))
const ownerOptions = computed(() => asOptions(props.options?.owners || [], 'Unassigned'))
const repeatOptions = asOptions(REPEATS, 'Does not repeat')

watch(open, (isOpen) => {
	if (!isOpen) return
	Object.assign(form, {
		subject: '',
		project: props.options?.projects?.[0]?.value || '',
		campaign: props.campaign || '',
		task_type: '',
		// Only someone on the team can own a task; default to the person creating it when they are.
		assignee: (props.options?.owners || []).some((o) => o.value === user) ? user : '',
		exp_end_date: '',
		repeat: '',
		description: '',
	})
})

async function submit() {
	saving.value = true
	try {
		await call('ob_revops.tasks.marketing.create_task', {
			...form,
			subject: form.subject.trim(),
			campaign: form.campaign || undefined,
			task_type: form.task_type || undefined,
			assignee: form.assignee || undefined,
			exp_end_date: form.exp_end_date || undefined,
			repeat: form.repeat || undefined,
			description: form.description || undefined,
		})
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
