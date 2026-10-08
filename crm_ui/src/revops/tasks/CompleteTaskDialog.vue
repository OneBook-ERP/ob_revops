<template>
	<Dialog v-model:open="open" :title="`Done · ${task?.title || ''}`" size="lg">
		<form class="flex flex-col gap-4" @submit.prevent>
			<FormControl v-model="outcome" type="select" label="How did it go?" :options="outcomeOptions" />
			<fieldset class="flex flex-col gap-3 rounded-md border border-outline-gray-2 p-3">
				<legend class="px-1 text-sm font-medium text-ink-gray-7">Next step</legend>
				<FormControl v-model="nextTitle" label="What happens next" placeholder="e.g. Send the proposal" />
				<div class="grid gap-3 sm:grid-cols-2">
					<FormControl v-model="nextType" type="select" label="Type" :options="typeOptions" />
					<FormControl v-model="nextDue" type="datetime-local" label="When" />
				</div>
				<p class="text-sm text-ink-gray-5">Leave it empty if this {{ about }} needs nothing more.</p>
			</fieldset>
		</form>
		<template #actions>
			<div class="flex items-center justify-end gap-2">
				<Button label="Cancel" @click="open = false" />
				<Button variant="solid" :label="nextTitle.trim() ? 'Done and book next' : 'Done'" :loading="saving" @click="submit" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Dialog, FormControl, toast } from 'frappe-ui'
import { call } from '@/revops/api'
import { addDays, todayISO } from '@/revops/design/dates'
import { OUTCOMES, TASK_TYPES, asOptions } from './options'

const props = defineProps({ task: { type: Object, default: null } })
const emit = defineEmits(['completed'])
const open = defineModel('open', { type: Boolean, default: false })

const outcomeOptions = asOptions(OUTCOMES)
const typeOptions = asOptions(TASK_TYPES)
const outcome = ref('Done')
const nextTitle = ref('')
const nextType = ref('Follow-up')
const nextDue = ref('')
const saving = ref(false)
const about = computed(() => (props.task?.route?.includes('/deals/') ? 'deal' : 'lead'))

watch(open, (isOpen) => {
	if (!isOpen) return
	outcome.value = /call/i.test(props.task?.title || '') ? 'Connected' : 'Done'
	nextTitle.value = ''
	nextType.value = 'Follow-up'
	nextDue.value = `${addDays(todayISO(), 1)}T10:00`
})

async function submit() {
	saving.value = true
	try {
		const result = await call('ob_revops.tasks.outcomes.complete_task', {
			name: props.task.name,
			outcome: outcome.value,
			next_title: nextTitle.value.trim() || undefined,
			next_type: nextType.value,
			next_due: nextDue.value ? nextDue.value.replace('T', ' ') : undefined,
		})
		if (result?.next_step_needed) toast.warning(`No next step on this ${about.value} yet — it may go quiet.`)
		else toast.success(result?.next_task ? 'Done · next step booked' : `Done · ${props.task.title}`)
		emit('completed', result)
		open.value = false
	} catch (error) {
		toast.error(error.message)
	} finally {
		saving.value = false
	}
}
</script>
