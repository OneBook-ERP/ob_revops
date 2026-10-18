<template>
	<nav class="flex gap-1" :aria-label="label">
		<Button
			v-for="tab in tabs"
			:key="tab.route"
			:label="tab.label"
			:variant="route.name === tab.route ? 'subtle' : 'ghost'"
			:aria-current="route.name === tab.route ? 'page' : undefined"
			@click="router.push({ name: tab.route })"
		/>
	</nav>
</template>

<script setup>
// Pages that share one sidebar entry: each keeps its own route, the tabs move between them.
import { Button } from 'frappe-ui'
import { useRoute, useRouter } from 'vue-router'

defineProps({
	tabs: { type: Array, required: true },
	label: { type: String, default: 'Section' },
})

const route = useRoute()
const router = useRouter()
</script>
