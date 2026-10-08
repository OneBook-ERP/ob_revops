<template>
	<div class="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
		<StatTile
			label="Speed to lead"
			:value="data.speed_to_lead.median_hours"
			format="hours"
			:sub="`median · ${pct(data.speed_to_lead.coverage)} of leads have a first response`"
			hint="First responded on − lead created"
		/>
		<StatTile label="Average response" :value="data.speed_to_lead.avg_hours" format="hours" />
		<StatTile label="Tasks done" :value="data.tasks.done" />
		<StatTile label="Overdue tasks" :value="data.tasks.overdue" sub="right now" />
		<StatTile label="Calls logged" :value="data.calls.total" :sub="`${data.calls.connected} completed`" />
	</div>

	<Section title="Rep scorecard" hint="Leads by owner created in the range; tasks, calls, wins and hours in the range">
		<DataTable :columns="scoreColumns" :rows="data.scorecard" />
	</Section>

	<div class="grid gap-8 lg:grid-cols-2">
		<Section v-if="data.tasks.by_type" title="Tasks done by type">
			<DataTable :columns="countColumns('Type')" :rows="entries(data.tasks.by_type)" />
		</Section>
		<Section v-if="data.tasks.by_outcome" title="Task outcomes">
			<DataTable :columns="countColumns('Outcome')" :rows="entries(data.tasks.by_outcome)" />
		</Section>
	</div>

	<Section title="Hours by activity" :hint="data.show_money ? 'The sales and marketing team, from My Day' : 'Your own hours, from My Day'">
		<Empty v-if="!data.hours.available">Hours appear once My Day time entries exist.</Empty>
		<DataTable
			v-else
			:columns="[
				{ key: 'user', label: 'Person' },
				{ key: 'activity_type', label: 'Activity' },
				{ key: 'hours', label: 'Hours', format: 'hours' },
			]"
			:rows="data.hours.rows"
		/>
	</Section>
</template>

<script setup>
import { computed } from 'vue'
import { pct } from '../format'
import DataTable from '../parts/DataTable.vue'
import Empty from '../parts/Empty.vue'
import Section from '../parts/Section.vue'
import StatTile from '../parts/StatTile.vue'

const props = defineProps({ data: { type: Object, required: true } })

const scoreColumns = computed(() => [
	{ key: 'full_name', label: 'Rep' },
	{ key: 'leads', label: 'Leads', format: 'num' },
	{ key: 'worked', label: 'Worked', format: 'num', hint: 'Moved past New' },
	{ key: 'mqls', label: 'MQLs', format: 'num' },
	{ key: 'median_response_hours', label: 'Speed to lead', format: 'hours' },
	{ key: 'calls', label: 'Calls', format: 'num' },
	{ key: 'tasks_done', label: 'Tasks done', format: 'num' },
	{ key: 'overdue', label: 'Overdue', format: 'num' },
	{ key: 'deals_won', label: 'Won', format: 'num' },
	...(props.data.show_money ? [{ key: 'won_value', label: 'Won value', format: 'inr' }] : []),
	{ key: 'hours', label: 'Hours', format: 'hours' },
])

const countColumns = (label) => [
	{ key: 'key', label },
	{ key: 'count', label: 'Tasks', format: 'num' },
]

function entries(counts) {
	return Object.entries(counts || {}).map(([key, count]) => ({ key, count }))
}
</script>
