<template>
	<Empty v-if="!data.show_money">Unit economics are visible to Sales Managers, Marketing Managers and System Managers.</Empty>
	<template v-else>
		<Notes :notes="data.notes" />

		<Section title="Acquisition cost" hint="New customers = won deals closed in the range, upsells excluded">
			<div class="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
				<StatTile label="New customers" :value="data.new_customers" />
				<StatTile label="Ad spend" :value="data.ad_spend" format="inr" />
				<StatTile label="Tools" :value="data.tools_cost" format="inr" hint="Monthly tools cost × the range" />
				<StatTile label="Team time" :value="data.team_cost" format="inr" :sub="`${hours(data.team_hours)} on submitted timesheets`" />
				<StatTile label="Paid CAC" :value="data.paid_cac" format="inr" hint="Ad spend ÷ new customers" />
				<StatTile label="Blended CAC" :value="data.blended_cac" format="inr" hint="(Ad spend + tools + team time) ÷ new customers" />
				<StatTile label="CAC payback" :value="data.payback_months" format="months" hint="CAC ÷ (new MRR per customer × gross margin)" />
			</div>
		</Section>

		<Section title="Revenue" :hint="`Churn ${data.assumptions.monthly_churn}%/month, gross margin ${data.assumptions.gross_margin}% — set in FCRM Settings → RevOps`">
			<div class="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
				<StatTile label="New MRR" :value="data.new_mrr" format="inr" />
				<StatTile label="Upsell MRR" :value="data.expansion_mrr" format="inr" />
				<StatTile label="ARR (run-rate)" :value="data.arr" format="inr" hint="12 × hosting MRR of every won, unchurned deal up to the end date" />
				<StatTile label="Implementation" :value="data.implementation_revenue" format="inr" />
				<StatTile label="Support AMC" :value="data.support_amc" format="inr" />
				<StatTile label="LTV" :value="data.ltv" format="inr" hint="MRR per customer × gross margin ÷ monthly churn" />
				<StatTile label="LTV : CAC" :value="data.ltv_to_cac" format="times" />
			</div>
		</Section>

		<Section title="By close month">
			<BarChart title="New MRR" :rows="data.by_month" x="month" :series="[{ key: 'new_mrr', label: 'New MRR' }]" />
			<DataTable
				:columns="[
					{ key: 'month', label: 'Month' },
					{ key: 'new_customers', label: 'New customers', format: 'num' },
					{ key: 'new_mrr', label: 'New MRR', format: 'inr' },
					{ key: 'implementation_revenue', label: 'Implementation', format: 'inr' },
				]"
				:rows="data.by_month"
			/>
		</Section>
	</template>
</template>

<script setup>
import { hours } from '../format'
import BarChart from '../parts/BarChart.vue'
import DataTable from '../parts/DataTable.vue'
import Empty from '../parts/Empty.vue'
import Notes from '../parts/Notes.vue'
import Section from '../parts/Section.vue'
import StatTile from '../parts/StatTile.vue'

defineProps({ data: { type: Object, required: true } })
</script>
