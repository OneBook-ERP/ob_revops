<template>
	<div>
		<div class="mb-1 flex items-center justify-stretch gap-2 py-1 text-base">
			<div class="inline-flex flex-wrap items-center gap-1 text-ink-gray-5">
				<span class="font-medium text-ink-gray-8">{{ __('WhatsApp') }}</span>
				<span>{{ summary }}</span>
			</div>
			<div class="ml-auto whitespace-nowrap">
				<TimelineTimestamp :date="activity.creation" />
			</div>
		</div>
		<div
			class="flex cursor-pointer flex-col gap-2 rounded-5 border border-outline-elevation-2 bg-surface-elevation-1 px-3 py-2.5 text-ink-gray-9"
			role="button"
			:title="__('Open the WhatsApp tab')"
			@click="emit('open')"
		>
			<div class="line-clamp-2 text-p-base">
				<span class="font-medium">{{ data.preview_from }}:</span>
				{{ data.preview }}
			</div>
			<div class="flex flex-wrap items-center gap-2">
				<Badge v-if="data.sent" :label="__('{0} sent', [data.sent])" />
				<Badge v-if="data.received" :label="__('{0} received', [data.received])" />
				<Badge v-if="data.failed" theme="red" :label="__('Not delivered')" />
				<Badge v-else-if="data.status" :label="__(statusLabel)" />
			</div>
		</div>
	</div>
</template>

<script setup>
// One burst of WhatsApp messages in CRM's Activity feed (marketing.whatsapp_activity).
import { computed } from 'vue'
import { Badge } from 'frappe-ui'
import TimelineTimestamp from '@/components/Activities/TimelineTimestamp.vue'

const props = defineProps({ activity: { type: Object, required: true } })
const emit = defineEmits(['open'])

const data = computed(() => props.activity.data || {})
const summary = computed(() =>
	data.value.count === 1 ? __('1 message') : __('{0} messages', [data.value.count]),
)
// onechat stores Meta's lower-case delivery states.
const STATUS = { sent: 'Sent', success: 'Sent', delivered: 'Delivered', read: 'Read' }
const statusLabel = computed(() => STATUS[(data.value.status || '').toLowerCase()] || data.value.status)
</script>
