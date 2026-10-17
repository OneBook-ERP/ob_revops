<template>
	<ul v-if="notes?.length" class="flex flex-col gap-1 rounded-md bg-surface-amber-1 px-4 py-3 text-sm text-ink-amber-9">
		<li v-for="note in notes" :key="note">{{ note }}</li>
	</ul>
</template>

<script setup>
defineProps({ notes: { type: Array, default: () => [] } })
</script>
