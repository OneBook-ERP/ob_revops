<template>
	<Notes :notes="data.notes" />

	<div class="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
		<StatTile label="Leads" :value="data.totals.leads" />
		<StatTile label="MQLs" :value="data.totals.mqls" />
		<StatTile label="MQL rate" :value="data.totals.mql_rate" format="pct" />
		<StatTile label="SQLs" :value="data.totals.sqls" hint="Leads converted to a deal" />
		<StatTile label="Won" :value="data.totals.won" />
		<template v-if="data.show_money">
			<StatTile label="Ad spend" :value="data.totals.spend" format="inr" />
			<StatTile label="CPL" :value="data.totals.cpl" format="inr" hint="Ad spend ÷ leads" />
			<StatTile label="Cost per MQL" :value="data.totals.cost_per_mql" format="inr" />
		</template>
	</div>

	<Section title="By channel" hint="Leads created in the range, by their recorded source">
		<BarChart
			title="Leads and MQLs by channel"
			:rows="data.by_channel"
			x="channel"
			:series="[{ key: 'leads', label: 'Leads' }, { key: 'mqls', label: 'MQLs' }]"
		/>
		<DataTable :columns="[{ key: 'channel', label: 'Channel' }, { key: 'channel_group', label: 'Group' }, ...funnelColumns(data.show_money)]" :rows="data.by_channel" />
	</Section>

	<Section title="By campaign">
		<DataTable :columns="campaignColumns" :rows="data.by_campaign" />
	</Section>

	<Section title="Ad platforms" hint="Impressions, clicks and spend from Ad Spend Daily">
		<Empty v-if="!data.platforms">Ad platform numbers appear once ad spend is imported.</Empty>
		<DataTable v-else :columns="platformColumns" :rows="data.platforms" />
	</Section>

	<Section title="Organic" hint="Sessions, search clicks and views, beside the leads each channel brought">
		<Empty v-if="!data.organic.available">Organic numbers appear once GA4, Search Console or YouTube are connected.</Empty>
		<DataTable
			v-else
			:columns="[
				{ key: 'platform', label: 'Platform' },
				{ key: 'headline_metric', label: 'Metric' },
				{ key: 'headline', label: 'Total', format: 'num' },
				{ key: 'details', label: 'Details' },
				{ key: 'leads', label: 'Leads', format: 'num' },
			]"
			:rows="data.organic.rows"
		/>
	</Section>

	<Section title="Offers" hint="Which call to action brings MQLs">
		<DataTable
			:columns="[{ key: 'offer', label: 'Offer' }, ...funnelColumns(false)]"
			:rows="data.offers"
		/>
	</Section>
</template>

<script setup>
import { computed } from 'vue'
import { funnelColumns } from '../columns'
import BarChart from '../parts/BarChart.vue'
import DataTable from '../parts/DataTable.vue'
import Empty from '../parts/Empty.vue'
import Notes from '../parts/Notes.vue'
import Section from '../parts/Section.vue'
import StatTile from '../parts/StatTile.vue'

const props = defineProps({ data: { type: Object, required: true } })

const campaignColumns = computed(() => [
	{ key: 'campaign', label: 'Campaign' },
	{ key: 'channel', label: 'Channel' },
	...funnelColumns(props.data.show_money),
	{ key: 'target_leads', label: 'Target leads', format: 'num' },
	{ key: 'target_mqls', label: 'Target MQLs', format: 'num' },
	...(props.data.show_money ? [{ key: 'target_cpl', label: 'Target CPL', format: 'inr' }] : []),
])

const platformColumns = computed(() => [
	{ key: 'platform', label: 'Platform' },
	{ key: 'impressions', label: 'Impressions', format: 'num' },
	{ key: 'clicks', label: 'Clicks', format: 'num' },
	{ key: 'ctr', label: 'CTR', format: 'pct' },
	...(props.data.show_money
		? [
				{ key: 'spend', label: 'Spend', format: 'inr' },
				{ key: 'cpc', label: 'CPC', format: 'inr' },
				{ key: 'cpm', label: 'CPM', format: 'inr' },
			]
		: []),
	{ key: 'platform_leads', label: 'Platform leads', format: 'num', hint: 'Leads the ad platform reports' },
	{ key: 'crm_leads', label: 'CRM leads', format: 'num', hint: 'Leads in CRM with this channel' },
])
</script>
