<template>
	<header v-if="inSettings" class="flex flex-wrap items-center justify-between gap-2 px-8 pt-8 pb-2">
		<div class="flex items-center gap-2"><slot name="left-header" /></div>
		<div class="flex items-center gap-2"><slot name="right-header" /></div>
	</header>
	<LayoutHeader v-else>
		<template #left-header><slot name="left-header" /></template>
		<template #right-header><slot name="right-header" /></template>
	</LayoutHeader>
</template>

<script setup>
// CRM's LayoutHeader teleports into the page header, which a pane inside the
// Settings modal must not touch; there the header renders in place.
import { inject } from 'vue'
import LayoutHeader from '@/components/LayoutHeader.vue'

const inSettings = inject('revopsInSettings', false)
</script>
