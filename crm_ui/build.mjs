// Build CRM's own frontend with OneBook's additions, served in place of CRM's.
//
// Frappe serves a www page from the app installed last
// (frappe/website/page_renderers/template_page.py walks installed apps in
// reverse), and ob_revops is installed after crm, so ob_revops/www/crm.html
// replaces CRM's /crm page. This script makes that page from CRM's current
// source every build: copy it, apply a few anchored edits, add src/revops, build.
//
// Each edit names the exact text it expects. When a CRM release changes that
// text the build stops with the edit's name, instead of shipping a CRM that
// quietly lost our page or lost CRM's own change.

import { cpSync, existsSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync, copyFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import path from 'node:path'

const here = import.meta.dirname
const app = path.resolve(here, '..')
// Overridable so a check can build against a CRM whose code has moved.
const crmFrontend = process.env.OB_REVOPS_CRM_FRONTEND || path.resolve(app, '../crm/frontend')
// Sits at apps/ob_revops/crm_frontend so CRM's relative paths
// ('../../frappe/ui/src' and friends) still resolve to the same places.
const work = path.join(app, 'crm_frontend')
const outDir = path.join(app, 'ob_revops/public/crm')
const htmlTarget = path.join(app, 'ob_revops/www/crm.html')
const BASE = '/assets/ob_revops/crm/'

// Pages added to CRM's sidebar, one JSON file each in crm_ui/pages/ so
// several pieces of work can add pages without touching this script:
// { "label", "icon" (lucide name), "route" (route name), "path", "component"
//   (relative to src/revops), "order" (position after Dashboard),
//   "sidebar" (false: reached through another page's tabs),
//   "settings" (true: also a pane in CRM's Settings modal, for "roles") }
const pages = readdirSync(path.join(here, 'pages'))
	.filter((file) => file.endsWith('.json'))
	.map((file) => JSON.parse(readFileSync(path.join(here, 'pages', file), 'utf8')))
	.sort((a, b) => (a.order ?? 100) - (b.order ?? 100) || a.label.localeCompare(b.label))
const sidebarPages = pages.filter((page) => page.sidebar !== false)
const settingsPages = pages.filter((page) => page.settings)

const iconName = (page) => `RevopsIcon${page.route.replace(/[^A-Za-z0-9]/g, '')}`

const paneName = (page) => `RevopsPane${page.route.replace(/[^A-Za-z0-9]/g, '')}`

// Defined once at module level so a re-render of the modal keeps the pane mounted.
const settingsPane = (page) =>
	`import ${iconName(page)} from '~icons/lucide/${page.icon}'\n` +
	`const ${paneName(page)} = markRaw({\n` +
	`  render: () => h(RevopsSettingsPane, { page: revopsAsync(() => import('@/revops/${page.component}')) }),\n` +
	`})\n`

const settingsItem = (page) =>
	`        {\n` +
	`          label: __('${page.label}'),\n` +
	`          icon: ${iconName(page)},\n` +
	`          component: ${paneName(page)},\n` +
	`          condition: () => (window.revops_roles || []).some((role) => ${JSON.stringify(page.roles || ['System Manager'])}.includes(role)),\n` +
	`        },\n`

const PAGE_EDITS = [
	{
		name: 'sidebar: page icons',
		file: 'src/utils/navigation.js',
		find: `import LucideLayoutDashboard from '~icons/lucide/layout-dashboard'\n`,
		replace:
			`import LucideLayoutDashboard from '~icons/lucide/layout-dashboard'\n` +
			sidebarPages.map((page) => `import ${iconName(page)} from '~icons/lucide/${page.icon}'\n`).join(''),
	},
	{
		name: 'sidebar: pages after Dashboard',
		file: 'src/utils/navigation.js',
		find: `    route: 'Dashboard',\n    desktopOnly: true,\n  },\n`,
		replace:
			`    route: 'Dashboard',\n    desktopOnly: true,\n  },\n` +
			sidebarPages
				.map((page) => `  { label: '${page.label}', icon: ${iconName(page)}, route: '${page.route}', desktopOnly: true },\n`)
				.join(''),
	},
	{
		name: 'router: pages',
		file: 'src/router.js',
		find: `    component: () => import('@/pages/Dashboard.vue'),\n  },\n`,
		replace:
			`    component: () => import('@/pages/Dashboard.vue'),\n  },\n` +
			pages
				.map(
					(page) =>
						`  {\n    path: '${page.path}',\n    name: '${page.route}',\n    component: () => import('@/revops/${page.component}'),\n  },\n`,
				)
				.join(''),
	},
	{
		name: 'settings: imports',
		file: 'src/components/Settings/Settings.vue',
		find: `import SlaConfig from './Sla/SlaConfig.vue'\n`,
		replace:
			`import SlaConfig from './Sla/SlaConfig.vue'\n` +
			`import { defineAsyncComponent as revopsAsync } from 'vue'\n` +
			`import RevopsSettingsPane from '@/revops/components/SettingsPane.vue'\n` +
			settingsPages.map(settingsPane).join(''),
	},
	{
		name: 'settings: RevOps group',
		file: 'src/components/Settings/Settings.vue',
		find: `  return _tabs.filter((tab) => {\n`,
		replace:
			`  _tabs.push({\n    label: __('RevOps'),\n    items: [\n` +
			settingsPages.map(settingsItem).join('') +
			`    ],\n` +
			`    condition: () => (window.revops_roles || []).some((role) => ${JSON.stringify([...new Set(settingsPages.flatMap((page) => page.roles || ['System Manager']))])}.includes(role)),\n` +
			`  })\n\n` +
			`  return _tabs.filter((tab) => {\n`,
	},
]

// The Tasks page's Create opens RevOps' New task dialog: a task for a project, a lead or a deal.
const TASK_EDITS = [
	{
		name: 'tasks: create opens New task',
		file: 'src/pages/Tasks.vue',
		find: `        @click="createTask"\n`,
		replace: `        @click="revopsNewTask = true"\n`,
	},
	{
		name: 'tasks: New task dialog',
		file: 'src/pages/Tasks.vue',
		find: `  </LayoutHeader>\n`,
		replace: `  </LayoutHeader>\n  <RevopsNewTask v-model:open="revopsNewTask" defaultFor="CRM Lead" @created="tasks.reload()" />\n`,
	},
	{
		name: 'tasks: New task import',
		file: 'src/pages/Tasks.vue',
		find: `import { computed, ref } from 'vue'\n`,
		replace: `import { computed, ref } from 'vue'\nimport RevopsNewTask from '@/revops/tasks/NewTaskDialog.vue'\n`,
	},
	{
		name: 'tasks: New task state',
		file: 'src/pages/Tasks.vue',
		find: `const showDeleteTaskModal = ref(false)\n`,
		replace: `const showDeleteTaskModal = ref(false)\nconst revopsNewTask = ref(false)\n`,
	},
]

// WhatsApp bursts in the Activity feed, beside calls and emails. The server adds
// them (marketing.whatsapp_activity); these edits draw them and reload on a message.
const ACTIVITY = 'src/components/Activities/Activities.vue'
const ACTIVITY_EDITS = [
	{
		name: 'activities: WhatsApp row',
		file: ACTIVITY,
		find:
			`          <div\n            v-else-if="\n              activity.activity_type == 'incoming_call' ||\n` +
			`              activity.activity_type == 'outgoing_call'\n            "\n            class="mb-4"\n          >\n`,
		replace:
			`          <div\n            v-else-if="activity.activity_type == 'whatsapp'"\n            class="mb-4"\n          >\n` +
			`            <RevopsWhatsAppActivity :activity="activity" @open="changeTabTo('whatsapp')" />\n          </div>\n` +
			`          <div\n            v-else-if="\n              activity.activity_type == 'incoming_call' ||\n` +
			`              activity.activity_type == 'outgoing_call'\n            "\n            class="mb-4"\n          >\n`,
	},
	{
		name: 'activities: WhatsApp icon',
		file: ACTIVITY,
		find: `      activity.activity_type == 'communication'\n    )\n      return\n`,
		replace:
			`      activity.activity_type == 'communication'\n    )\n      return\n` +
			`    if (activity.activity_type == 'whatsapp') {\n      activity.icon = WhatsAppIcon\n      return\n    }\n`,
	},
	{
		name: 'activities: WhatsApp icon height',
		file: ACTIVITY,
		find: `                  'outgoing_call',\n                ].includes(activity.activity_type),\n`,
		replace: `                  'outgoing_call',\n                  'whatsapp',\n                ].includes(activity.activity_type),\n`,
	},
	{
		name: 'activities: reload on a WhatsApp message',
		file: ACTIVITY,
		find: `      whatsappMessages.reload()\n    }\n  })\n`,
		replace: `      whatsappMessages.reload()\n      all_activities.reload()\n    }\n  })\n`,
	},
	{
		name: 'activities: WhatsApp row import',
		file: ACTIVITY,
		find: `import WhatsAppArea from '@/components/Activities/WhatsAppArea.vue'\n`,
		replace:
			`import WhatsAppArea from '@/components/Activities/WhatsAppArea.vue'\n` +
			`import RevopsWhatsAppActivity from '@/revops/marketing/WhatsAppActivity.vue'\n`,
	},
]

// A partner lead becomes a Sales Partner ("Make partner"), never a deal; the
// server refuses it too (sales.partners.deal_before_insert).
const LEAD_EDITS = [
	{
		name: 'lead: no Convert to Deal on a partner lead',
		file: 'src/pages/Lead.vue',
		find: `      <Tooltip\n        :disabled="!isLeadConversionDisabled"\n`,
		replace: `      <Tooltip\n        v-if="doc.custom_lead_type !== 'Partner'"\n        :disabled="!isLeadConversionDisabled"\n`,
	},
]

const EDITS = [
	...PAGE_EDITS,
	...TASK_EDITS,
	...ACTIVITY_EDITS,
	...LEAD_EDITS,
	{
		name: 'vite: build into ob_revops',
		file: 'vite.config.js',
		find: `        indexHtmlPath: '../crm/www/crm.html',\n`,
		// frappe-ui copies the built index.html to indexHtmlPath (relative to the
		// work dir). Keep that copy inside the work dir; build.mjs writes crm.html.
		replace: `        outDir: '../ob_revops/public/crm',\n        indexHtmlPath: 'dist-index.html',\n`,
	},
	{
		// Source maps roughly double the build's memory; on a shared bench
		// box that got the build killed (exit 137). Production needs none.
		name: 'vite: no source maps',
		file: 'vite.config.js',
		find: `        sourcemap: true,\n`,
		replace: `        sourcemap: false,\n`,
	},
]

function step(message) {
	console.log(`[ob_revops crm build] ${message}`)
}

function applyEdit({ name, file, find, replace }) {
	const target = path.join(work, file)
	const source = readFileSync(target, 'utf8')
	const count = source.split(find).length - 1
	if (count !== 1) {
		throw new Error(
			`Edit "${name}" expected its anchor once in ${file}, found it ${count} times. ` +
				'CRM changed this file; update the edit in ob_revops/crm_ui/build.mjs.',
		)
	}
	writeFileSync(target, source.replace(find, replace))
}

// A build that cannot finish must not leave the previous CRM bundle serving
// /crm against a newer CRM backend, and must not fail `bench build` for every
// other app. Removing the page first means a failure falls back to CRM's own.
rmSync(htmlTarget, { force: true })

try {
	if (!existsSync(path.join(crmFrontend, 'node_modules'))) {
		throw new Error(`CRM's frontend has no node_modules at ${crmFrontend}. Run "bench build --app crm" first.`)
	}

	step('copying CRM frontend')
	rmSync(work, { recursive: true, force: true })
	cpSync(crmFrontend, work, {
		recursive: true,
		filter: (source) => !/[\\/](node_modules|dist)$/.test(source),
	})
	// Reuse CRM's installed packages rather than installing a second copy.
	symlinkSync(path.join(crmFrontend, 'node_modules'), path.join(work, 'node_modules'), 'dir')

	step('adding src/revops')
	cpSync(path.join(here, 'src/revops'), path.join(work, 'src/revops'), { recursive: true })

	for (const edit of EDITS) {
		step(`edit: ${edit.name}`)
		applyEdit(edit)
	}

	step('building')
	execFileSync(path.join(work, 'node_modules/.bin/vite'), ['build', `--base=${BASE}`], {
		cwd: work,
		stdio: 'inherit',
	})

	// Only a finished build replaces /crm. Until this line runs, Frappe keeps
	// serving CRM's own page (or the previous good build).
	copyFileSync(path.join(outDir, 'index.html'), htmlTarget)
	step(`done: ${path.relative(app, htmlTarget)} now serves /crm`)
} catch (error) {
	console.error(
		'\n' +
			'='.repeat(72) +
			`\n[ob_revops] CRM override NOT built: ${error.message}\n` +
			'/crm is serving Frappe CRM without My Day until this is fixed in ob_revops/crm_ui/build.mjs.\n' +
			'='.repeat(72),
	)
}
