<template>
	<div class="flex flex-col gap-2">
		<ol v-if="modelValue.length" class="flex flex-col gap-1">
			<li v-for="(user, i) in modelValue" :key="user" class="flex items-center gap-2 rounded-md bg-surface-gray-1 px-3 py-1.5 text-base">
				<span v-if="ordered" class="w-5 text-sm tabular-nums text-ink-gray-5">{{ i + 1 }}.</span>
				<span class="flex-1 truncate text-ink-gray-8">{{ label(user) }}</span>
				<template v-if="ordered">
					<Button variant="ghost" :icon="LucideArrowUp" :disabled="i === 0" aria-label="Move up" @click="move(i, -1)" />
					<Button variant="ghost" :icon="LucideArrowDown" :disabled="i === modelValue.length - 1" aria-label="Move down" @click="move(i, 1)" />
				</template>
				<Button variant="ghost" :icon="LucideX" aria-label="Remove" @click="remove(i)" />
			</li>
		</ol>
		<div v-if="!max || modelValue.length < max" class="w-72">
			<FormControl type="select" :options="choices" :modelValue="''" @update:modelValue="add" :aria-label="addLabel" />
		</div>
	</div>
</template>

<script setup>
// An ordered list of people picked from the system users.
import { computed } from 'vue'
import { Button, FormControl } from 'frappe-ui'
import LucideArrowDown from '~icons/lucide/arrow-down'
import LucideArrowUp from '~icons/lucide/arrow-up'
import LucideX from '~icons/lucide/x'

const props = defineProps({
	modelValue: { type: Array, default: () => [] },
	users: { type: Array, default: () => [] },
	ordered: { type: Boolean, default: false },
	max: { type: Number, default: 0 },
	addLabel: { type: String, default: 'Add' },
})
const emit = defineEmits(['update:modelValue'])

const label = (user) => props.users.find((u) => u.name === user)?.full_name || user
const choices = computed(() => [
	{ label: `+ ${props.addLabel}`, value: '' },
	...props.users.filter((u) => !props.modelValue.includes(u.name)).map((u) => ({ label: u.full_name || u.name, value: u.name })),
])

function add(user) {
	if (user) emit('update:modelValue', [...props.modelValue, user])
}
function remove(i) {
	emit('update:modelValue', props.modelValue.filter((_, j) => j !== i))
}
function move(i, step) {
	const list = [...props.modelValue]
	;[list[i], list[i + step]] = [list[i + step], list[i]]
	emit('update:modelValue', list)
}
</script>
