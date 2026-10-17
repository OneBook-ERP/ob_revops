<template>
	<div class="flex min-w-0 flex-col gap-1 rounded-md border border-outline-gray-1 bg-surface-base px-4 py-3">
		<span class="truncate text-sm text-ink-gray-5" :title="hint || label">{{ label }}</span>
		<span class="truncate text-2xl font-semibold tabular-nums text-ink-gray-9">{{ shown }}</span>
		<span v-if="sub" class="truncate text-sm text-ink-gray-5">{{ sub }}</span>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { FORMATS } from '../format'

const props = defineProps({
	label: { type: String, required: true },
	value: { default: null },
	format: { type: String, default: 'num' },
	sub: { type: String, default: '' },
	hint: { type: String, default: '' },
})

const shown = computed(() => FORMATS[props.format](props.value))
</script>
