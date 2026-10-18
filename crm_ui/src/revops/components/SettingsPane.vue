<template>
	<div class="h-full">
		<component :is="page" />
	</div>
</template>

<script setup>
import { provide } from 'vue'

defineProps({ page: { type: [Object, Function], required: true } })
provide('revopsInSettings', true)
</script>
