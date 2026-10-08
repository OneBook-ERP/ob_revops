<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Insights</span>
					<span class="text-sm text-ink-gray-5">{{ subtitle }}</span>
				</div>
			</template>
			<template #right-header>
				<Button label="Refresh" :loading="state.loading" @click="state.reload()" />
			</template>
		</LayoutHeader>

		<div class="border-b border-outline-gray-1 px-5 pt-3 pb-2">
			<TabButtons v-model="tab" :options="tabOptions" />
		</div>
		<FilterBar v-model="filters" :options="options.data" :slices="current.slices" />

		<div class="min-h-0 flex-1 overflow-y-auto">
			<p v-if="state.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
				{{ state.error.message }}
			</p>
			<!-- Until the new tab's answer arrives, the old tab's data has the wrong shape. -->
			<p v-else-if="state.data?.tab !== tab" class="m-5 text-sm text-ink-gray-5">Loading…</p>
			<div v-else :class="['flex flex-col gap-8 p-5 transition-opacity', state.loading && 'opacity-60']">
				<component :is="current.component" :data="state.data" />
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, TabButtons } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { useQuery } from '../useQuery'
import FilterBar from './FilterBar.vue'
import MarketingTab from './tabs/MarketingTab.vue'
import FunnelTab from './tabs/FunnelTab.vue'
import SalesTab from './tabs/SalesTab.vue'
import EconomicsTab from './tabs/EconomicsTab.vue'
import ActivityTab from './tabs/ActivityTab.vue'
import QualityTab from './tabs/QualityTab.vue'

const ALL = ['channel', 'campaign', 'owner']
const TABS = {
	marketing: { label: 'Marketing', component: MarketingTab, slices: ALL },
	funnel: { label: 'Funnel', component: FunnelTab, slices: ALL },
	sales: { label: 'Sales', component: SalesTab, slices: ALL },
	economics: { label: 'Unit economics', component: EconomicsTab, slices: ALL },
	activity: { label: 'Activity', component: ActivityTab, slices: ['owner'] },
	quality: { label: 'Data quality', component: QualityTab, slices: ALL },
}
const FILTER_KEYS = ['from_date', 'to_date', 'cohort', 'channel_group', 'channel', 'campaign', 'owner']

const route = useRoute()
const router = useRouter()

// Tab and filters live in the URL, so a view can be shared as a link.
const tab = ref(TABS[route.query.tab] ? route.query.tab : 'marketing')
const filters = reactive(Object.fromEntries(FILTER_KEYS.map((key) => [key, route.query[key] || ''])))

const options = useQuery('ob_revops.insights.api.options', () => ({}))
watch(
	() => options.data,
	(data) => {
		if (!data) return
		filters.from_date ||= data.defaults.from_date
		filters.to_date ||= data.defaults.to_date
	},
)

const current = computed(() => TABS[tab.value])
const tabOptions = computed(() =>
	Object.entries(TABS)
		.filter(([key]) => key !== 'economics' || options.data?.show_money !== false)
		.map(([value, t]) => ({ label: t.label, value })),
)

const state = useQuery('ob_revops.insights.api.get', () => {
	const params = { tab: tab.value }
	for (const key of FILTER_KEYS) {
		if (!filters[key]) continue
		if (!current.value.slices.includes('channel') && ['channel', 'channel_group'].includes(key)) continue
		if (!current.value.slices.includes('campaign') && key === 'campaign') continue
		params[key] = filters[key]
	}
	return params
})

watch([tab, filters], () => {
	const query = { tab: tab.value }
	for (const key of FILTER_KEYS) if (filters[key]) query[key] = filters[key]
	router.replace({ query })
})

const subtitle = computed(() => {
	const scope = state.data?.scope
	if (!scope) return ''
	return filters.cohort ? `Leads created in ${filters.cohort}` : `${scope.from_date} → ${scope.to_date}`
})
</script>
