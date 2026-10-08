<template>
	<div class="flex flex-wrap items-end gap-3 border-b border-outline-gray-1 px-5 py-3">
		<label class="flex flex-col gap-1 text-sm text-ink-gray-5">
			Cohort month
			<select v-model="model.cohort" :class="control">
				<option value="">Date range</option>
				<option v-for="m in options?.months || []" :key="m" :value="m">{{ m }}</option>
			</select>
		</label>
		<template v-if="!model.cohort">
			<label class="flex flex-col gap-1 text-sm text-ink-gray-5">
				From
				<input v-model="model.from_date" type="date" :class="control" />
			</label>
			<label class="flex flex-col gap-1 text-sm text-ink-gray-5">
				To
				<input v-model="model.to_date" type="date" :class="control" />
			</label>
		</template>
		<label v-if="uses('channel')" class="flex flex-col gap-1 text-sm text-ink-gray-5">
			Channel group
			<select v-model="model.channel_group" :class="control">
				<option value="">All</option>
				<option v-for="g in options?.channel_groups || []" :key="g" :value="g">{{ g }}</option>
			</select>
		</label>
		<label v-if="uses('channel')" class="flex flex-col gap-1 text-sm text-ink-gray-5">
			Channel
			<select v-model="model.channel" :class="control">
				<option value="">All</option>
				<option v-for="c in channels" :key="c.name" :value="c.name">{{ c.name }}</option>
			</select>
		</label>
		<label v-if="uses('campaign')" class="flex flex-col gap-1 text-sm text-ink-gray-5">
			Campaign
			<select v-model="model.campaign" :class="[control, 'max-w-60']">
				<option value="">All</option>
				<option v-for="c in options?.campaigns || []" :key="c" :value="c">{{ c }}</option>
			</select>
		</label>
		<label v-if="uses('owner')" class="flex flex-col gap-1 text-sm text-ink-gray-5">
			Owner
			<select v-model="model.owner" :class="control">
				<option value="">Everyone</option>
				<option v-for="o in options?.owners || []" :key="o.name" :value="o.name">{{ o.full_name || o.name }}</option>
			</select>
		</label>
		<Button v-if="sliced" variant="ghost" label="Clear filters" @click="clear" />
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { Button } from 'frappe-ui'

const props = defineProps({
	options: { type: Object, default: null },
	// Which slices this tab understands: any of 'channel', 'campaign', 'owner'.
	slices: { type: Array, default: () => ['channel', 'campaign', 'owner'] },
})
const model = defineModel({ type: Object, required: true })

const control =
	'h-7 rounded border border-outline-gray-2 bg-surface-base px-2 text-base text-ink-gray-8 focus:border-outline-gray-4 focus:outline-none'

const channels = computed(() =>
	(props.options?.channels || []).filter((c) => !model.value.channel_group || c.channel_group === model.value.channel_group),
)
const sliced = computed(() => ['channel_group', 'channel', 'campaign', 'owner', 'cohort'].some((k) => model.value[k]))

function uses(slice) {
	return props.slices.includes(slice)
}

function clear() {
	Object.assign(model.value, { cohort: '', channel_group: '', channel: '', campaign: '', owner: '' })
}
</script>
