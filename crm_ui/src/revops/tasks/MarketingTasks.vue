<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Marketing Tasks</span>
					<span class="text-sm text-ink-gray-5">{{ subtitle }}</span>
				</div>
			</template>
			<template #right-header>
				<Button variant="solid" label="New task" @click="newOpen = true" />
			</template>
		</LayoutHeader>

		<div class="flex flex-wrap items-end gap-3 border-b border-outline-gray-2 px-5 py-3">
			<FormControl class="w-56" type="select" label="Campaign" :model-value="filters.campaign" :options="campaignOptions" @update:model-value="setFilter('campaign', $event)" />
			<FormControl class="w-48" type="select" label="Owner" :model-value="filters.owner" :options="ownerOptions" @update:model-value="setFilter('owner', $event)" />
			<FormControl class="w-40" type="select" label="Status" :model-value="filters.status" :options="STATUS_OPTIONS" @update:model-value="setFilter('status', $event)" />
			<FormControl class="w-56" type="select" label="Project" :model-value="filters.project" :options="projectOptions" @update:model-value="setFilter('project', $event)" />
			<Button v-if="filtered" variant="ghost" label="Clear filters" @click="clearFilters" />
		</div>

		<p v-if="board.error" class="m-5 rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
			{{ board.error.message }}
		</p>
		<div v-else class="grid min-h-0 flex-1 gap-4 overflow-y-auto p-5 md:grid-cols-3">
			<section v-for="column in visibleColumns" :key="column.key" class="flex min-h-0 flex-col rounded-lg bg-surface-gray-1 p-3">
				<h2 class="mb-3 flex items-baseline gap-2 text-base font-semibold text-ink-gray-8">
					{{ column.label }}
					<span class="text-sm font-normal tabular-nums text-ink-gray-5">{{ column.tasks.length }}</span>
				</h2>
				<p v-if="board.loaded && !column.tasks.length" class="rounded-md border border-dashed border-outline-gray-2 px-3 py-4 text-center text-sm text-ink-gray-4">
					{{ EMPTY[column.key] }}
				</p>
				<ul class="flex flex-col gap-2">
					<li v-for="task in column.tasks" :key="task.name" class="rounded-md border border-outline-gray-2 bg-surface-white p-3 shadow-sm">
						<a :href="`/ob-projects/?task=${encodeURIComponent(task.name)}`" target="_blank" rel="noopener" class="block text-base font-medium leading-snug text-ink-gray-9 hover:underline">
							{{ task.subject }}
						</a>
						<p class="mt-0.5 truncate text-sm text-ink-gray-5">
							{{ task.project_name || task.project }}<template v-if="task.context_doctype === 'UTM Campaign' && task.context_record"> · {{ task.context_record }}</template>
						</p>
						<div class="mt-2 flex flex-wrap items-center gap-1.5">
							<Badge v-if="task.task_type" theme="gray" :label="task.task_type" />
							<Badge v-if="dueBadge(task)" :theme="dueBadge(task).tone" :label="dueBadge(task).label" />
							<span v-for="person in task.assignees" :key="person.user || person.name" class="rounded bg-surface-gray-2 px-1.5 py-0.5 text-xs text-ink-gray-6">
								{{ firstName(person) }}
							</span>
							<Button v-if="nextMove(task)" class="ml-auto" size="sm" :label="nextMove(task).label" :loading="moving === task.name" @click="move(task)" />
						</div>
					</li>
				</ul>
			</section>
		</div>

		<NewMarketingTaskDialog v-model:open="newOpen" :options="board.data?.options" :campaign="filters.campaign" @created="board.reload()" />
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Badge, Button, FormControl, toast } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { call } from '@/revops/api'
import { useQuery } from '@/revops/useQuery'
import { dueInfo, todayISO } from '@/revops/design/dates'
import NewMarketingTaskDialog from './NewMarketingTaskDialog.vue'
import { asOptions } from './options'

const FILTERS = ['campaign', 'owner', 'status', 'project']
const STATUS_OPTIONS = asOptions(
	[
		{ label: 'To do', value: 'todo' },
		{ label: 'In progress', value: 'doing' },
		{ label: 'Done', value: 'done' },
	],
	'Any status',
)
const EMPTY = { todo: 'Nothing waiting.', doing: 'Nothing in progress.', done: 'Nothing finished in the last two weeks.' }

const route = useRoute()
const router = useRouter()
const filters = computed(() => Object.fromEntries(FILTERS.map((key) => [key, route.query[key] || ''])))
const filtered = computed(() => FILTERS.some((key) => filters.value[key]))

const board = useQuery('ob_revops.tasks.marketing.get_board', () => ({ ...filters.value }))
const options = computed(() => board.data?.options || {})
const campaignOptions = computed(() =>
	asOptions((options.value.campaigns || []).map((c) => ({ label: c.status ? `${c.label} · ${c.status}` : c.label, value: c.value })), 'All campaigns'),
)
const ownerOptions = computed(() => asOptions(options.value.owners || [], 'Anyone'))
const projectOptions = computed(() => asOptions(options.value.projects || [], 'All internal projects'))
const visibleColumns = computed(() => (board.data?.columns || []).filter((c) => !filters.value.status || c.key === filters.value.status))
const subtitle = computed(() => {
	const open = (board.data?.columns || []).filter((c) => c.key !== 'done').reduce((sum, c) => sum + c.tasks.length, 0)
	return board.loaded ? `${open} open${filters.value.campaign ? ` for ${filters.value.campaign}` : ''}` : ''
})

const newOpen = ref(false)
const moving = ref(null)
const today = todayISO()

function setFilter(key, value) {
	router.replace({ query: { ...route.query, [key]: value || undefined } })
}

function clearFilters() {
	router.replace({ query: {} })
}

function dueBadge(task) {
	return task.cycle_status === 'Closed' ? null : dueInfo(task.exp_end_date, today)
}

function firstName(person) {
	return (person.full_name || person.user || person.name || '').split(' ')[0]
}

function nextMove(task) {
	if (['Created', 'Assigned'].includes(task.cycle_status)) return { to: 'In Progress', label: 'Start' }
	if (task.cycle_status === 'In Progress') return { to: 'Closed', label: 'Done' }
	return null
}

async function move(task) {
	const next = nextMove(task)
	moving.value = task.name
	try {
		await call('ob_projects.api.lifecycle.transition_task', { task_name: task.name, to_status: next.to })
		toast.success(`${next.label === 'Done' ? 'Done' : 'Started'} · ${task.subject}`)
	} catch (error) {
		toast.error(error.message)
	} finally {
		moving.value = null
	}
	board.reload()
}
</script>
