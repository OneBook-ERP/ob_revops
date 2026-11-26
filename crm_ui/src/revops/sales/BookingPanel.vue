<template>
	<Panel title="Demo booking link">
		<p class="text-sm text-ink-gray-5">
			A public page where the prospect picks a free time from the deal owner's working hours and My Day.
			Booking makes a Demo task and moves the deal to Demo / Process Audit.
		</p>
		<div v-if="link" class="mt-3 break-all rounded bg-surface-gray-1 px-2 py-1.5 text-sm text-ink-gray-8">{{ link }}</div>
		<div class="mt-3 flex gap-2">
			<Button :label="link ? 'Copy again' : 'Copy link'" :loading="loading" @click="copy" />
			<Button v-if="link" variant="ghost" label="Open" @click="window.open(link, '_blank')" />
		</div>
	</Panel>
</template>

<script setup>
import { ref } from 'vue'
import { Button, toast } from 'frappe-ui'
import { call } from '@/revops/api'
import Panel from '@/revops/sales/Panel.vue'

const props = defineProps({ deal: { type: String, required: true } })
const link = ref('')
const loading = ref(false)
const window = globalThis

async function copy() {
	loading.value = true
	try {
		link.value = link.value || (await call('ob_revops.sales.booking.get_booking_link', { doctype: 'CRM Deal', name: props.deal }))
		await navigator.clipboard.writeText(link.value)
		toast.success('Booking link copied')
	} catch (error) {
		toast.error(error.message || 'Copy failed; select the link above instead.')
	} finally {
		loading.value = false
	}
}
</script>
