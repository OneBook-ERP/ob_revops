<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-center gap-2">
					<button v-if="deal" class="text-lg font-medium text-ink-gray-5 hover:text-ink-gray-8" @click="router.push({ name: 'Sales Cycle' })">
						Sales Cycle
					</button>
					<span v-else class="text-lg font-medium text-ink-gray-9">Sales Cycle</span>
					<template v-if="deal">
						<span class="text-ink-gray-4">/</span>
						<span class="text-lg font-medium text-ink-gray-9">{{ deal }}</span>
					</template>
				</div>
			</template>
			<template #right-header>
				<template v-if="deal">
					<Button label="Open deal" @click="router.push({ name: 'Deal', params: { dealId: deal } })" />
				</template>
				<template v-else>
					<Button :variant="scope === 'mine' ? 'solid' : 'subtle'" label="My deals" @click="scope = 'mine'" />
					<Button :variant="scope === 'all' ? 'solid' : 'subtle'" label="All deals" @click="scope = 'all'" />
				</template>
			</template>
		</LayoutHeader>
		<DealCycle v-if="deal" :key="deal" :deal="deal" class="min-h-0 flex-1" />
		<SalesBoard v-else :scope="scope" class="min-h-0 flex-1" />
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import SalesBoard from '@/revops/sales/SalesBoard.vue'
import DealCycle from '@/revops/sales/DealCycle.vue'

const route = useRoute()
const router = useRouter()
const deal = computed(() => route.params.deal || null)
const scope = ref('mine')
</script>
