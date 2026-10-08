<template>
	<Dialog v-model:open="open" :title="block ? 'Edit this time' : 'Log time'" size="lg">
		<form class="flex flex-col gap-4" @submit.prevent>
			<FormControl v-model="title" label="What you did" placeholder="e.g. Team call, prospect research" />
			<div class="grid gap-3 sm:grid-cols-3">
				<FormControl v-model="activityType" type="select" label="Activity" :options="activityOptions" />
				<FormControl v-model="startMin" type="select" label="From" :options="START_OPTIONS" />
				<FormControl v-model="durationMin" type="select" label="For" :options="DURATION_OPTIONS" />
			</div>
		</form>
		<template #actions>
			<div class="flex items-center justify-end gap-2">
				<Button v-if="block" variant="ghost" label="Remove" :loading="removing" @click="remove" />
				<Button label="Cancel" @click="open = false" />
				<Button variant="solid" :label="block ? 'Save' : 'Log it'" :disabled="!title.trim()" :loading="saving" @click="submit" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, Dialog, FormControl, toast } from 'frappe-ui'
import { call } from '@/revops/api'
import { parseDate, toISODateTime } from '@/revops/design/dates'
import { atMinutes, clockLabel, formatDuration, minutesOfDay } from '@/revops/design/schedule'

const START_OPTIONS = Array.from({ length: (22 - 6) * 4 }, (_, step) => 6 * 60 + step * 15).map((minutes) => ({
	label: clockLabel(minutes),
	value: String(minutes),
}))
const DURATION_OPTIONS = [15, 30, 45, 60, 90, 120, 180, 240].map((minutes) => ({
	label: formatDuration(minutes),
	value: String(minutes),
}))

const props = defineProps({
	block: { type: Object, default: null },
	date: { type: String, required: true },
	activityTypes: { type: Array, default: () => [] },
	defaultActivityType: { type: String, default: null },
})
const emit = defineEmits(['saved'])
const open = defineModel('open', { type: Boolean, default: false })

const title = ref('')
const activityType = ref(null)
// Selects hand values back as strings; kept as strings and converted on save.
const startMin = ref('540')
const durationMin = ref('30')
const saving = ref(false)
const removing = ref(false)
const activityOptions = computed(() => props.activityTypes.map((name) => ({ label: name, value: name })))

watch(open, (isOpen) => {
	if (!isOpen) return
	const block = props.block
	title.value = block?.title || ''
	activityType.value = block?.activity_type || props.defaultActivityType
	startMin.value = String(block ? minutesOfDay(parseDate(block.from_time)) : 9 * 60)
	durationMin.value = String(block ? Math.max(15, Math.round((parseDate(block.to_time) - parseDate(block.from_time)) / 60000)) : 30)
})

async function submit() {
	saving.value = true
	const start = Number(startMin.value)
	const slot = {
		from_time: toISODateTime(atMinutes(props.date, start)),
		to_time: toISODateTime(atMinutes(props.date, start + Number(durationMin.value))),
	}
	try {
		if (props.block) {
			await call('ob_projects.api.blocks.move_block', { name: props.block.name, ...slot })
			await call('ob_projects.api.blocks.describe_block', {
				name: props.block.name,
				title: title.value.trim(),
				activity_type: activityType.value,
			})
		} else {
			await call('ob_projects.api.blocks.create_block', { ...slot, title: title.value.trim(), activity_type: activityType.value })
		}
		emit('saved')
		open.value = false
	} catch (error) {
		toast.error(error.message)
	} finally {
		saving.value = false
	}
}

async function remove() {
	removing.value = true
	try {
		await call('ob_projects.api.blocks.delete_block', { name: props.block.name })
		emit('saved')
		open.value = false
	} catch (error) {
		toast.error(error.message)
	} finally {
		removing.value = false
	}
}
</script>
