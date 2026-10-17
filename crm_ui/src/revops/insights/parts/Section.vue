<template>
	<section class="flex min-w-0 flex-col gap-3">
		<header class="flex items-baseline gap-2">
			<h2 class="text-base font-semibold text-ink-gray-8">{{ title }}</h2>
			<span v-if="hint" class="text-sm text-ink-gray-5">{{ hint }}</span>
		</header>
		<slot />
	</section>
</template>

<script setup>
defineProps({
	title: { type: String, required: true },
	hint: { type: String, default: '' },
})
</script>
