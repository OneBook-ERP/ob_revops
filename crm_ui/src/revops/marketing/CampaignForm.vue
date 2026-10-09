<template>
	<div class="grid gap-4 sm:grid-cols-2">
		<FormControl v-if="isNew" class="sm:col-span-2" label="Name" :model-value="modelValue.name" placeholder="Google Ads – Process Audit Q4" required @update:model-value="set('name', $event)" />
		<FormControl type="select" label="Status" :options="STATUSES" :model-value="modelValue.campaign_status" @update:model-value="set('campaign_status', $event)" />
		<FormControl type="select" label="Channel" :options="channelOptions" :model-value="modelValue.channel || ''" @update:model-value="set('channel', $event)" />
		<FormControl type="select" label="Owner" :options="userOptions" :model-value="modelValue.campaign_owner || ''" @update:model-value="set('campaign_owner', $event)" />
		<FormControl type="select" label="Offer" :options="offerOptions" :model-value="modelValue.offer || ''" description="The call-to-action this campaign drives; fills the offer on its leads." @update:model-value="set('offer', $event)" />
		<FormControl class="sm:col-span-2" label="Landing page" type="url" :model-value="modelValue.landing_page || ''" placeholder="https://onebook.app/process-audit" @update:model-value="set('landing_page', $event)" />
		<FormControl label="Start date" type="date" :model-value="modelValue.start_date || ''" @update:model-value="set('start_date', $event)" />
		<FormControl label="End date" type="date" :model-value="modelValue.end_date || ''" @update:model-value="set('end_date', $event)" />
	</div>
</template>

<script setup>
// Props: modelValue (campaign fields), options (from campaigns.get_options), isNew.
import { computed } from 'vue'
import { FormControl } from 'frappe-ui'
import { options as toOptions } from './format'

const props = defineProps({ modelValue: { type: Object, required: true }, options: { type: Object, default: null }, isNew: Boolean })
const emit = defineEmits(['update:modelValue'])

const STATUSES = ['Planned', 'Live', 'Paused', 'Done']
const channelOptions = computed(() => toOptions((props.options?.channels || []).map((c) => ({ label: `${c.name}${c.channel_group ? ` (${c.channel_group})` : ''}`, value: c.name })), 'No channel'))
const offerOptions = computed(() => toOptions(props.options?.offers, 'No offer'))
const userOptions = computed(() => toOptions((props.options?.users || []).map((u) => ({ label: u.full_name || u.name, value: u.name })), 'No owner'))

function set(field, value) {
	emit('update:modelValue', { ...props.modelValue, [field]: value })
}
</script>
