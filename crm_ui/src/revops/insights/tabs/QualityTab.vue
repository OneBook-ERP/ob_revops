<template>
	<div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
		<StatTile label="Leads checked" :value="data.total" />
		<StatTile v-for="gap in gaps" :key="gap.key" :label="gap.label" :value="data[gap.key].pct" format="pct" :sub="`${data[gap.key].count} leads`" />
		<StatTile label="Duplicates" :value="data.duplicates.pct" format="pct" :sub="`${data.duplicates.leads} leads · same mobile or email`" />
	</div>

	<div class="grid gap-8 lg:grid-cols-2">
		<Section v-for="gap in gaps" :key="gap.key" :title="gap.label" :hint="gap.hint">
			<DataTable :columns="leadCard" :rows="data[gap.key].sample" empty="None — good." />
		</Section>
	</div>

	<Section title="Possible duplicates" hint="Last 10 digits of the mobile, or the email ignoring case">
		<DataTable
			:columns="[
				{ key: 'match', label: 'Match' },
				{ key: 'key', label: 'Value' },
				{ key: 'leads', label: 'Leads', value: (row) => row.leads.map((l) => l.lead_name || l.name).join(', ') },
			]"
			:rows="data.duplicates.groups"
			empty="No duplicates found."
		/>
		<router-link
			v-if="data.duplicates.groups.length"
			:to="{ name: 'Lead Lists', query: { tab: 'Duplicates' } }"
			class="text-sm text-ink-gray-7 underline underline-offset-2 hover:text-ink-gray-9"
		>
			Merge them in Lead Lists → Duplicates
		</router-link>
	</Section>
</template>

<script setup>
import { leadCard } from '../columns'
import DataTable from '../parts/DataTable.vue'
import Section from '../parts/Section.vue'
import StatTile from '../parts/StatTile.vue'

defineProps({ data: { type: Object, required: true } })

const gaps = [
	{ key: 'unattributed', label: 'Unattributed', hint: 'No source, or a source in the Unknown group' },
	{ key: 'missing_icp_fit', label: 'Missing ICP fit' },
	{ key: 'no_owner', label: 'No owner' },
	{ key: 'inbound_without_offer', label: 'Inbound without offer', hint: 'Inbound channel, but no call to action recorded' },
]
</script>
