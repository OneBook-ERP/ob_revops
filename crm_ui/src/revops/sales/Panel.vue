<template>
	<section class="rounded-lg border border-outline-gray-2 bg-surface-white">
		<header class="flex items-center justify-between gap-2 border-b border-outline-gray-1 px-4 py-3">
			<h2 class="text-base font-semibold text-ink-gray-8">{{ title }}</h2>
			<slot name="actions" />
		</header>
		<div class="p-4 text-base text-ink-gray-7">
			<slot />
		</div>
	</section>
</template>

<script setup>
defineProps({ title: { type: String, required: true } })
</script>
