<template>
	<ol class="flex flex-wrap gap-1" aria-label="Deal stages">
		<li
			v-for="(stage, index) in pipeline"
			:key="stage"
			:aria-current="stage === status ? 'step' : undefined"
			:class="[
				'flex-1 whitespace-nowrap rounded px-2 py-1.5 text-center text-sm',
				stage === status
					? 'bg-surface-gray-7 font-medium text-ink-white'
					: index < current
						? 'bg-surface-gray-3 text-ink-gray-7'
						: 'bg-surface-gray-1 text-ink-gray-5',
			]"
		>
			{{ stage }}
		</li>
		<li v-if="offPath" class="whitespace-nowrap rounded bg-surface-red-2 px-2 py-1.5 text-sm font-medium text-ink-red-4" aria-current="step">
			{{ status }}
		</li>
	</ol>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ pipeline: { type: Array, required: true }, status: { type: String, required: true } })
const current = computed(() => props.pipeline.indexOf(props.status))
const offPath = computed(() => current.value === -1)
</script>
