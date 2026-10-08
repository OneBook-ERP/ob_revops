<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<div class="flex items-baseline gap-2">
					<span class="text-lg font-medium text-ink-gray-9">Team Setup</span>
					<span v-if="users.length" class="text-sm text-ink-gray-5">{{ readyCount }} of {{ users.length }} ready for My Day</span>
				</div>
			</template>
			<template #right-header>
				<Button label="Refresh" :loading="team.loading" @click="team.reload()" />
			</template>
		</LayoutHeader>

		<div class="min-h-0 flex-1 overflow-y-auto p-5">
			<p v-if="team.error" class="rounded-md border border-outline-red-2 bg-surface-red-1 p-4 text-base text-ink-red-4">
				{{ team.error.message }}
			</p>
			<template v-else>
				<p class="mb-4 max-w-3xl text-sm text-ink-gray-5">
					My Day books time as timesheet hours, so everyone in sales and marketing needs an Employee record and the
					Projects User role on top of Sales User. Roles are fixed here; Employee records are created in Desk because
					they carry HR details.
				</p>
				<p v-if="team.loaded && !users.length" class="rounded-md border border-dashed border-outline-gray-2 px-3 py-4 text-center text-sm text-ink-gray-4">
					Nobody has a sales or marketing role yet.
				</p>
				<table v-else-if="users.length" class="w-full max-w-5xl text-left text-base">
					<thead>
						<tr class="border-b border-outline-gray-2 text-sm text-ink-gray-5">
							<th class="py-2 pr-4 font-normal">Person</th>
							<th class="py-2 pr-4 font-normal">Employee</th>
							<th class="py-2 pr-4 font-normal">Sales User</th>
							<th class="py-2 pr-4 font-normal">Projects User</th>
							<th class="py-2 font-normal"><span class="sr-only">Actions</span></th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="row in users" :key="row.user" class="border-b border-outline-gray-1">
							<td class="py-2.5 pr-4">
								<span class="block font-medium text-ink-gray-9">{{ row.full_name }}</span>
								<span class="block text-sm text-ink-gray-5">{{ row.user }}</span>
							</td>
							<td class="py-2.5 pr-4">
								<a
									v-if="row.employee"
									:href="`/app/employee/${encodeURIComponent(row.employee)}`"
									target="_blank"
									rel="noopener"
									class="text-ink-gray-8 underline decoration-outline-gray-3 underline-offset-2"
								>{{ row.employee }}</a>
								<a
									v-else
									:href="`/app/employee/new?user_id=${encodeURIComponent(row.user)}`"
									target="_blank"
									rel="noopener"
									class="text-ink-amber-3 underline decoration-outline-amber-2 underline-offset-2"
								>Create in Desk</a>
							</td>
							<td class="py-2.5 pr-4"><Badge v-bind="mark(row.sales_user)" /></td>
							<td class="py-2.5 pr-4"><Badge v-bind="mark(row.projects_user)" /></td>
							<td class="py-2.5 text-right">
								<Badge v-if="row.ready" theme="green" label="Ready" />
								<Button
									v-else-if="!row.sales_user || !row.projects_user"
									label="Add missing roles"
									:loading="fixing === row.user"
									@click="fix(row)"
								/>
								<span v-else class="text-sm text-ink-gray-5">Needs an Employee</span>
							</td>
						</tr>
					</tbody>
				</table>
			</template>
		</div>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { Badge, Button, toast } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { call } from '@/revops/api'
import { useQuery } from '@/revops/useQuery'

const team = useQuery('ob_revops.foundations.team.get_team', () => ({}))
const users = computed(() => team.data?.users || [])
const readyCount = computed(() => users.value.filter((row) => row.ready).length)
const fixing = ref(null)

function mark(has) {
	return has ? { theme: 'green', label: 'Yes' } : { theme: 'red', label: 'Missing' }
}

async function fix(row) {
	fixing.value = row.user
	try {
		await call('ob_revops.foundations.team.fix_roles', { user: row.user })
		toast.success(`Roles added · ${row.full_name}`)
	} catch (error) {
		toast.error(error.message)
	}
	fixing.value = null
	team.reload()
}
</script>
