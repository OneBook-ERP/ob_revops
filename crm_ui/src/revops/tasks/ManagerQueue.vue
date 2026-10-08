<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Manager Queue</span>
					<span v-if="queue.data" class="text-sm text-ink-gray-5">
						{{ totals.overdue_tasks }} overdue · {{ totals.stalled_deals }} stalled · {{ totals.no_next_step }} without a next step
					</span>
				</div>
			</template>
			<template #right-header>
				<Button label="Refresh" :loading="queue.loading" @click="queue.reload()" />
			</template>
		</LayoutHeader>

		<p v-if="queue.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">{{ queue.error.message }}</p>
		<div v-else class="min-h-0 flex-1 overflow-y-auto p-5">
			<p v-if="queue.loaded && !reps.length" class="text-base text-ink-gray-5">Nothing needs a nudge. Every open lead and deal has a next step.</p>
			<section v-for="rep in reps" :key="rep.user" class="mb-6 rounded-lg border border-outline-gray-2">
				<header class="flex items-baseline gap-3 border-b border-outline-gray-2 px-4 py-3">
					<h2 class="text-base font-semibold text-ink-gray-9">{{ rep.full_name }}</h2>
					<span class="text-sm text-ink-gray-5">{{ rep.total }} to look at</span>
				</header>
				<div class="grid gap-4 p-4 lg:grid-cols-3">
					<div v-for="list in LISTS" :key="list.key">
						<h3 class="mb-2 text-sm font-medium text-ink-gray-7">
							{{ list.label }} <span class="tabular-nums text-ink-gray-5">{{ rep[list.key].length }}</span>
						</h3>
						<p v-if="!rep[list.key].length" class="text-sm text-ink-gray-4">None.</p>
						<ul class="flex flex-col gap-1.5">
							<li v-for="row in rep[list.key].slice(0, SHOWN)" :key="row.name">
								<a :href="row.route" class="block rounded px-2 py-1 hover:bg-surface-gray-2">
									<span class="block truncate text-base text-ink-gray-9">{{ row.title }}</span>
									<span class="block truncate text-sm text-ink-gray-5">{{ list.detail(row) }}</span>
								</a>
							</li>
						</ul>
						<p v-if="rep[list.key].length > SHOWN" class="mt-1 px-2 text-sm text-ink-gray-5">and {{ rep[list.key].length - SHOWN }} more</p>
					</div>
				</div>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed } from 'vue'
import { Button } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { useQuery } from '@/revops/useQuery'
import { dueInfo, formatDate, todayISO } from '@/revops/design/dates'

const SHOWN = 8
const today = todayISO()
const LISTS = [
	{
		key: 'overdue_tasks',
		label: 'Overdue tasks',
		detail: (row) => [dueInfo(row.due_date, today)?.label, row.task_type, row.about].filter(Boolean).join(' · '),
	},
	{
		key: 'stalled_deals',
		label: 'Stalled deals',
		detail: (row) => [row.status, `last changed ${formatDate(row.modified)}`].join(' · '),
	},
	{
		key: 'no_next_step',
		label: 'No next step',
		detail: (row) => [row.doctype === 'CRM Deal' ? 'Deal' : 'Lead', row.status].join(' · '),
	},
]

const queue = useQuery('ob_revops.tasks.manager.get_queue', () => ({}))
const reps = computed(() => queue.data?.reps || [])
const totals = computed(() => queue.data?.totals || {})
</script>
