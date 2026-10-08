<template>
	<Dialog v-model:open="open" :title="`Submit ${formatDate(date, { weekday: 'long', day: 'numeric', month: 'long' })}`" size="3xl">
		<div class="flex flex-col gap-4">
			<p class="text-base text-ink-gray-6">These hours go to one timesheet for you, submitted. Corrections after that are made in Desk.</p>
			<table class="w-full text-base text-ink-gray-8">
				<thead>
					<tr class="border-b border-outline-gray-2 text-sm text-ink-gray-5">
						<th scope="col" class="py-1.5 text-left font-medium">Work</th>
						<th scope="col" class="py-1.5 text-left font-medium">Activity</th>
						<th scope="col" class="py-1.5 text-right font-medium">Time</th>
						<th scope="col" class="py-1.5 text-right font-medium">Hours</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="row in rows" :key="row.block" class="border-b border-outline-gray-1">
						<td class="py-2 pr-3 text-ink-gray-9">{{ row.title }}</td>
						<td class="py-2 pr-3 text-ink-gray-7">{{ row.activity_type || '—' }}</td>
						<td class="py-2 pr-3 text-right tabular-nums text-ink-gray-7">{{ formatTime(row.from_time) }}–{{ formatTime(row.to_time) }}</td>
						<td class="py-2 text-right tabular-nums text-ink-gray-7">{{ formatDuration(row.hours * 60) }}</td>
					</tr>
				</tbody>
				<tfoot>
					<tr class="font-medium text-ink-gray-9">
						<td class="py-2" colspan="3">{{ rows.length }} {{ rows.length === 1 ? 'entry' : 'entries' }}</td>
						<td class="py-2 text-right tabular-nums">{{ formatDuration(totalHours * 60) }}</td>
					</tr>
				</tfoot>
			</table>
			<FormControl v-model="note" type="textarea" label="Note (optional)" :rows="2" />
		</div>
		<template #actions>
			<div class="flex items-center justify-end gap-2">
				<Button label="Cancel" @click="open = false" />
				<Button variant="solid" label="Submit the day" :disabled="!rows.length" :loading="saving" @click="submit" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { ref } from 'vue'
import { Button, Dialog, FormControl, toast } from 'frappe-ui'
import { call } from '@/revops/api'
import { formatDate, formatTime } from '@/revops/design/dates'
import { formatDuration } from '@/revops/design/schedule'

const props = defineProps({
	date: { type: String, required: true },
	rows: { type: Array, default: () => [] },
	totalHours: { type: Number, default: 0 },
})
const emit = defineEmits(['submitted'])
const open = defineModel('open', { type: Boolean, default: false })
const note = ref('')
const saving = ref(false)

async function submit() {
	saving.value = true
	try {
		const day = await call('ob_projects.api.timesheets.submit_day', { date: props.date, note: note.value || null })
		toast.success(`Submitted as ${day.timesheet?.name}`)
		emit('submitted', day)
		open.value = false
		note.value = ''
	} catch (error) {
		toast.error(error.message)
	} finally {
		saving.value = false
	}
}
</script>
