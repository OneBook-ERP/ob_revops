<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<router-link v-if="selected" :to="{ name: 'Campaigns' }" class="text-lg font-medium text-ink-gray-5 hover:text-ink-gray-8">Campaigns</router-link>
					<PageTabs v-else :tabs="MARKETING_TABS" label="Marketing" />
					<template v-if="selected">
						<span class="text-ink-gray-4">/</span>
						<span class="text-lg font-medium text-ink-gray-9">{{ selected }}</span>
					</template>
					<span v-else class="text-sm text-ink-gray-5">{{ list.data ? `${list.data.length} campaigns` : '' }}</span>
				</div>
			</template>
			<template #right-header>
				<div v-if="!selected" class="flex gap-1" role="tablist" aria-label="View">
					<Button v-for="v in VIEWS" :key="v" role="tab" :aria-selected="view === v" :variant="view === v ? 'subtle' : 'ghost'" :label="v" @click="setView(v)" />
				</div>
				<Button v-if="!selected" variant="solid" label="New campaign" @click="openNew" />
			</template>
		</LayoutHeader>

		<CampaignDetail v-if="selected" :key="selected" :name="selected" :options="optionsState.data" @changed="list.reload()" />

		<div v-else class="min-h-0 flex-1 overflow-auto p-5">
			<p v-if="list.error" class="rounded-md bg-surface-red-1 p-4 text-ink-red-4">{{ list.error.message }}</p>
			<p v-else-if="list.loaded && !rows.length" class="rounded-md border border-dashed border-outline-gray-2 p-6 text-center text-ink-gray-5">
				No campaigns yet. Every lead, spend row and task can hang off one — start with "New campaign".
			</p>

			<table v-else-if="view === 'List'" class="w-full min-w-[60rem] border-separate border-spacing-0 text-base">
				<thead>
					<tr class="text-left text-sm text-ink-gray-5">
						<th v-for="c in COLUMNS" :key="c.key" :class="['border-b border-outline-gray-2 px-3 py-2 font-medium', c.num && 'text-right']">{{ c.label }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="row in rows" :key="row.name" class="cursor-pointer hover:bg-surface-gray-1" @click="open(row.name)">
						<td class="border-b border-outline-gray-1 px-3 py-2 font-medium text-ink-gray-9">
							<router-link :to="{ name: 'Campaigns', params: { campaign: row.name } }" class="hover:underline" @click.stop>{{ row.name }}</router-link>
						</td>
						<td class="border-b border-outline-gray-1 px-3 py-2"><Badge :label="row.campaign_status" :theme="STATUS_THEME[row.campaign_status]" variant="subtle" /></td>
						<td class="border-b border-outline-gray-1 px-3 py-2 text-ink-gray-7">{{ row.channel || '—' }}</td>
						<td class="border-b border-outline-gray-1 px-3 py-2 text-ink-gray-7">{{ userName(row.campaign_owner) }}</td>
						<td class="border-b border-outline-gray-1 px-3 py-2 text-ink-gray-7">{{ row.offer || '—' }}</td>
						<td v-for="c in NUMBERS" :key="c.key" class="border-b border-outline-gray-1 px-3 py-2 text-right tabular-nums text-ink-gray-8">{{ c.format(row[c.key]) }}</td>
					</tr>
				</tbody>
			</table>

			<div v-else class="grid min-w-[56rem] grid-cols-4 gap-4">
				<section
					v-for="status in STATUSES"
					:key="status"
					:aria-label="status"
					:class="['flex min-h-[20rem] flex-col rounded-lg border p-3', dropTarget === status ? 'border-outline-gray-4 bg-surface-gray-2' : 'border-outline-gray-2 bg-surface-gray-1']"
					@dragover.prevent="dropTarget = status"
					@dragleave="dropTarget = null"
					@drop.prevent="drop(status)"
				>
					<h2 class="mb-3 flex items-baseline gap-2 text-base font-semibold text-ink-gray-8">
						{{ status }} <span class="text-sm font-normal tabular-nums text-ink-gray-5">{{ byStatus[status].length }}</span>
					</h2>
					<ul class="flex flex-col gap-2">
						<li
							v-for="row in byStatus[status]"
							:key="row.name"
							draggable="true"
							class="cursor-grab rounded-md border border-outline-gray-2 bg-surface-white p-3 shadow-sm"
							@dragstart="dragging = row.name"
							@dragend="dragging = null"
						>
							<router-link :to="{ name: 'Campaigns', params: { campaign: row.name } }" class="font-medium text-ink-gray-9 hover:underline">{{ row.name }}</router-link>
							<p class="mt-1 text-sm text-ink-gray-5">{{ [row.channel, row.offer].filter(Boolean).join(' · ') || 'No channel yet' }}</p>
							<p class="mt-2 text-sm tabular-nums text-ink-gray-7">
								{{ row.leads }} leads · {{ row.mqls }} MQLs<template v-if="row.spend_inr !== null"> · {{ money(row.spend_inr) }}</template>
							</p>
							<label class="mt-2 block text-xs text-ink-gray-5">
								<span class="sr-only">Move {{ row.name }} to</span>
								<select class="mt-1 w-full rounded border-outline-gray-2 bg-surface-white py-1 text-sm" :value="row.campaign_status" @change="move(row.name, $event.target.value)">
									<option v-for="s in STATUSES" :key="s" :value="s">{{ s }}</option>
								</select>
							</label>
						</li>
					</ul>
				</section>
			</div>
			<p v-if="moveError" class="mt-3 text-sm text-ink-red-4">{{ moveError }}</p>
		</div>

		<Dialog v-model:open="newOpen" title="New campaign" size="xl">
			<CampaignForm v-model="draft" :options="optionsState.data" is-new />
			<p v-if="saveError" class="mt-3 text-sm text-ink-red-4">{{ saveError }}</p>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button label="Cancel" @click="newOpen = false" />
					<Button variant="solid" label="Create" :loading="saving" @click="create" />
				</div>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Badge, Button, Dialog } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import PageTabs from '../components/PageTabs.vue'
import { MARKETING_TABS } from '../components/tabs'
import { call } from '../api'
import { useQuery } from '../useQuery'
import CampaignDetail from './CampaignDetail.vue'
import CampaignForm from './CampaignForm.vue'
import { STATUS_THEME, money, number } from './format'

const VIEWS = ['List', 'Board']
const STATUSES = ['Planned', 'Live', 'Paused', 'Done']
const COLUMNS = [
	{ key: 'name', label: 'Campaign' },
	{ key: 'status', label: 'Status' },
	{ key: 'channel', label: 'Channel' },
	{ key: 'owner', label: 'Owner' },
	{ key: 'offer', label: 'Offer' },
	{ key: 'leads', label: 'Leads', num: true },
	{ key: 'mqls', label: 'MQLs', num: true },
	{ key: 'deals', label: 'Deals', num: true },
	{ key: 'won', label: 'Won', num: true },
	{ key: 'spend', label: 'Spend', num: true },
	{ key: 'cpl', label: 'CPL', num: true },
]
const NUMBERS = [
	{ key: 'leads', format: number },
	{ key: 'mqls', format: number },
	{ key: 'deals', format: number },
	{ key: 'won', format: number },
	{ key: 'spend_inr', format: money },
	{ key: 'cpl', format: money },
]

const route = useRoute()
const router = useRouter()
const selected = computed(() => route.params.campaign || null)
const view = ref(localStorage.getItem('ob_revops_campaign_view') || 'List')
const list = useQuery('ob_revops.marketing.campaigns.get_campaigns', () => ({}))
const optionsState = useQuery('ob_revops.marketing.campaigns.get_options', () => ({}))
const rows = computed(() => list.data || [])
const byStatus = computed(() => Object.fromEntries(STATUSES.map((s) => [s, rows.value.filter((r) => r.campaign_status === s)])))

function setView(v) {
	view.value = v
	localStorage.setItem('ob_revops_campaign_view', v)
}

function open(name) {
	router.push({ name: 'Campaigns', params: { campaign: name } })
}

function userName(user) {
	if (!user) return '—'
	return optionsState.data?.users?.find((u) => u.name === user)?.full_name || user
}

const dragging = ref(null)
const dropTarget = ref(null)
const moveError = ref('')

function drop(status) {
	dropTarget.value = null
	if (dragging.value) move(dragging.value, status)
}

async function move(name, status) {
	const row = rows.value.find((r) => r.name === name)
	if (!row || row.campaign_status === status) return
	const before = row.campaign_status
	row.campaign_status = status
	moveError.value = ''
	try {
		await call('ob_revops.marketing.campaigns.set_status', { name, status })
	} catch (error) {
		row.campaign_status = before
		moveError.value = error.message
	}
}

const newOpen = ref(false)
const draft = ref({})
const saving = ref(false)
const saveError = ref('')

function openNew() {
	draft.value = { name: '', campaign_status: 'Planned', channel: '', offer: '', landing_page: '', campaign_owner: '', start_date: '', end_date: '' }
	saveError.value = ''
	newOpen.value = true
}

async function create() {
	saving.value = true
	saveError.value = ''
	try {
		const name = await call('ob_revops.marketing.campaigns.save_campaign', { values: draft.value })
		newOpen.value = false
		list.reload()
		optionsState.reload()
		open(name)
	} catch (error) {
		saveError.value = error.message
	} finally {
		saving.value = false
	}
}
</script>
