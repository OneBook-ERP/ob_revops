<template>
	<div class="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
		<StatTile label="Open deals" :value="data.totals.open_deals" :sub="`${data.totals.on_hold} on hold`" />
		<template v-if="data.show_money">
			<StatTile label="Pipeline" :value="data.totals.value" format="inr" />
			<StatTile label="Weighted forecast" :value="data.totals.weighted" format="inr" hint="Value × probability" />
			<StatTile label="Velocity / month" :value="data.velocity.per_month" format="inr" hint="Open deals × avg won value × win rate ÷ days to win × 30" />
		</template>
		<StatTile label="Win rate" :value="winRate" format="pct" hint="Won ÷ (won + lost), closed in the range" />
		<StatTile label="Days to win" :value="data.cycle.avg_days_to_win" format="days" :sub="`median ${days(data.cycle.median_days_to_win)}`" />
		<StatTile label="Lead → won" :value="data.cycle.avg_days_lead_to_win" format="days" hint="From lead creation to close" />
	</div>

	<Section title="Pipeline by stage" hint="Today, whatever the date range">
		<BarChart
			title="Open deals by stage"
			:rows="data.pipeline"
			x="stage"
			:series="data.show_money ? [{ key: 'value', label: 'Value' }, { key: 'weighted', label: 'Weighted' }] : [{ key: 'deals', label: 'Deals' }]"
		/>
		<DataTable :columns="pipelineColumns" :rows="data.pipeline" />
	</Section>

	<Section v-if="data.show_money" title="Forecast by expected close month">
		<DataTable
			:columns="[
				{ key: 'month', label: 'Month' },
				{ key: 'deals', label: 'Deals', format: 'num' },
				{ key: 'value', label: 'Value', format: 'inr' },
				{ key: 'weighted', label: 'Weighted', format: 'inr' },
			]"
			:rows="data.forecast"
		/>
	</Section>

	<div class="grid gap-8 lg:grid-cols-2">
		<Section title="Win rate by source" hint="Deals closed in the range">
			<DataTable
				:columns="[
					{ key: 'source', label: 'Source' },
					{ key: 'won', label: 'Won', format: 'num' },
					{ key: 'lost', label: 'Lost', format: 'num' },
					{ key: 'win_rate', label: 'Win rate', format: 'pct' },
				]"
				:rows="data.win_rate"
			/>
		</Section>
		<Section title="Why we lose">
			<DataTable :columns="lossColumns('reason', 'Lost reason')" :rows="data.lost_reasons" empty="No lost deals in this range." />
			<DataTable :columns="lossColumns('competitor', 'Lost to')" :rows="data.competitors" empty="No losses to a named competitor." />
		</Section>
	</div>

	<div class="grid gap-8 lg:grid-cols-2">
		<Section title="Stalled deals" :hint="`${data.stalled.length} on hold`">
			<DataTable :columns="stalledColumns" :rows="data.stalled" empty="Nothing stalled." />
		</Section>
		<Section title="No next step" hint="Open deals with no open task and no next step written down">
			<DataTable :columns="cardColumns" :rows="data.no_next_step" empty="Every open deal has a next step." />
		</Section>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { dealLink } from '../columns'
import { days } from '../format'
import BarChart from '../parts/BarChart.vue'
import DataTable from '../parts/DataTable.vue'
import Section from '../parts/Section.vue'
import StatTile from '../parts/StatTile.vue'

const props = defineProps({ data: { type: Object, required: true } })

const money = (columns) => (props.data.show_money ? columns : [])
const winRate = computed(() => props.data.win_rate.at(-1)?.win_rate)

const pipelineColumns = computed(() => [
	{ key: 'stage', label: 'Stage' },
	{ key: 'deals', label: 'Deals', format: 'num' },
	...money([
		{ key: 'value', label: 'Value', format: 'inr' },
		{ key: 'weighted', label: 'Weighted', format: 'inr' },
	]),
])

const lossColumns = (key, label) => [
	{ key, label },
	{ key: 'deals', label: 'Deals', format: 'num' },
	...money([{ key: 'value', label: 'Value', format: 'inr' }]),
]

const cardColumns = computed(() => [
	{ key: 'organization', label: 'Deal', link: dealLink, value: (row) => row.organization || row.name },
	{ key: 'status', label: 'Stage' },
	{ key: 'owner', label: 'Owner' },
	...money([{ key: 'value', label: 'Value', format: 'inr' }]),
])

const stalledColumns = computed(() => [
	...cardColumns.value,
	{ key: 'follow_up_on', label: 'Follow up', value: (row) => (row.follow_up_overdue ? `${row.follow_up_on || 'none'} · overdue` : row.follow_up_on) },
])
</script>
