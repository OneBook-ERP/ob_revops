<template>
	<div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
		<StatTile
			v-for="step in steps"
			:key="step.key"
			:label="step.label"
			:value="data.totals[step.key]"
			:sub="step.key === 'leads' ? 'cohort' : `${pct(data.totals.rates[step.key])} of leads`"
		/>
	</div>

	<Section title="Funnel" hint="Leads created in the range, followed to wherever they got — whenever that was">
		<div class="h-72 rounded-md border border-outline-gray-1 bg-surface-base">
			<FunnelChart v-if="data.totals.leads" :config="funnelConfig" />
			<p v-else class="flex h-full items-center justify-center text-sm text-ink-gray-5">No leads in this range.</p>
		</div>
	</Section>

	<Section title="By lead-created month" hint="Each row is a cohort; later months have had less time to convert">
		<BarChart
			title="Cohorts"
			:rows="data.cohorts"
			x="month"
			:series="[
				{ key: 'leads', label: 'Leads' },
				{ key: 'mqls', label: 'MQLs' },
				{ key: 'sqls', label: 'SQLs' },
				{ key: 'won', label: 'Won' },
			]"
		/>
		<DataTable :columns="cohortColumns" :rows="data.cohorts" />
	</Section>

	<Section title="Time in each stage" hint="From the status change log; only stages that were left count">
		<div class="grid gap-4 lg:grid-cols-2">
			<DataTable :columns="stageColumns('Lead stage')" :rows="data.stage_time.leads" />
			<DataTable :columns="stageColumns('Deal stage')" :rows="data.stage_time.deals" />
		</div>
	</Section>

	<Section title="Attribution" hint="The same leads, credited four ways">
		<div class="grid gap-4 lg:grid-cols-2 2xl:grid-cols-4">
			<div v-for="model in models" :key="model.key" class="flex min-w-0 flex-col gap-2">
				<h3 class="text-sm font-medium text-ink-gray-7">{{ model.label }}</h3>
				<DataTable :columns="attributionColumns" :rows="data.attribution[model.key]" />
			</div>
		</div>
	</Section>
</template>

<script setup>
import { computed } from 'vue'
import { FunnelChart } from '@/revops/compat'
import { pct } from '../format'
import BarChart from '../parts/BarChart.vue'
import DataTable from '../parts/DataTable.vue'
import Section from '../parts/Section.vue'
import StatTile from '../parts/StatTile.vue'

const props = defineProps({ data: { type: Object, required: true } })

const steps = [
	{ key: 'leads', label: 'Leads' },
	{ key: 'mqls', label: 'MQL' },
	{ key: 'sqls', label: 'SQL' },
	{ key: 'demos', label: 'Demo' },
	{ key: 'proposals', label: 'Proposal' },
	{ key: 'won', label: 'Won' },
]

const funnelConfig = computed(() => ({
	title: 'Lead to won',
	data: steps.map((s) => ({ stage: s.label, count: props.data.totals[s.key] ?? 0 })),
	categoryColumn: 'stage',
	valueColumn: 'count',
	showPercentages: true,
}))

const cohortColumns = [
	{ key: 'month', label: 'Cohort' },
	...steps.map((s) => ({ key: s.key, label: s.label, format: 'num' })),
	{ key: 'won_rate', label: 'Lead → won', format: 'pct', value: (row) => row.rates.won },
]

const stageColumns = (label) => [
	{ key: 'stage', label },
	{ key: 'transitions', label: 'Left it', format: 'num' },
	{ key: 'avg_days', label: 'Average', format: 'days' },
	{ key: 'median_days', label: 'Median', format: 'days' },
]

const models = [
	{ key: 'channel', label: 'Channel (recorded source)' },
	{ key: 'first_touch', label: 'First touch' },
	{ key: 'last_touch', label: 'Last touch' },
	{ key: 'self_reported', label: 'Self-reported' },
]

const attributionColumns = [
	{ key: 'key', label: 'Credited to' },
	{ key: 'leads', label: 'Leads', format: 'num' },
	{ key: 'mqls', label: 'MQLs', format: 'num' },
	{ key: 'sqls', label: 'SQLs', format: 'num' },
	{ key: 'won', label: 'Won', format: 'num' },
]
</script>
