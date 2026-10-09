<template>
	<div class="flex h-full flex-col overflow-hidden">
		<LayoutHeader>
			<template #left-header>
				<span class="text-lg font-medium text-ink-gray-9">Event Capture</span>
			</template>
		</LayoutHeader>

		<div class="min-h-0 flex-1 overflow-auto p-4 sm:p-5">
			<form class="mx-auto flex max-w-md flex-col gap-4" @submit.prevent="save">
				<FormControl type="select" label="Event" :options="eventOptions" v-model="campaign" description="Stays picked between people." />

				<div v-if="canScan" class="rounded-lg border border-outline-gray-2 p-3">
					<Button :label="scanning ? 'Stop scanning' : 'Scan badge QR'" class="w-full" @click="scanning ? stopScan() : startScan()" />
					<video v-show="scanning" ref="videoRef" class="mt-3 w-full rounded" playsinline muted aria-label="Camera preview for the badge QR code"></video>
					<p v-if="scanMessage" class="mt-2 text-sm text-ink-gray-6" role="status">{{ scanMessage }}</p>
				</div>

				<div class="grid grid-cols-2 gap-3">
					<FormControl label="First name" v-model="person.first_name" required autocomplete="off" />
					<FormControl label="Last name" v-model="person.last_name" autocomplete="off" />
				</div>
				<FormControl label="Mobile" type="tel" inputmode="tel" v-model="person.mobile_no" />
				<FormControl label="Email" type="email" inputmode="email" v-model="person.email" />
				<FormControl label="Company" v-model="person.organization" />
				<FormControl label="Title" v-model="person.job_title" />
				<FormControl type="textarea" label="Notes" v-model="person.notes" placeholder="What they need, when to call" />

				<Button type="submit" variant="solid" size="md" label="Save and next" :loading="saving" :disabled="!person.first_name || !(person.mobile_no || person.email)" />
				<p v-if="error" class="text-sm text-ink-red-4" role="alert">{{ error }}</p>
			</form>

			<section v-if="captured.length" class="mx-auto mt-6 max-w-md" aria-labelledby="captured-heading">
				<h2 id="captured-heading" class="mb-2 text-base font-semibold text-ink-gray-8">Captured this session · {{ captured.length }}</h2>
				<ul class="flex flex-col gap-1">
					<li v-for="item in captured" :key="item.lead + item.at" class="flex items-baseline justify-between rounded px-2 py-1 hover:bg-surface-gray-1">
						<router-link :to="{ name: 'Lead', params: { leadId: item.lead } }" class="text-ink-gray-9 hover:underline">{{ item.name }}</router-link>
						<span class="text-sm text-ink-gray-5">{{ item.existing ? 'Already in CRM — noted' : 'New lead' }}</span>
					</li>
				</ul>
			</section>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { Button, FormControl } from 'frappe-ui'
import LayoutHeader from '@/components/LayoutHeader.vue'
import { call } from '../api'
import { useQuery } from '../useQuery'
import { options } from './format'

const events = useQuery('ob_revops.marketing.capture.event_campaigns', () => ({}))
const eventOptions = computed(() => options((events.data || []).map((c) => ({ label: `${c.name} (${c.campaign_status})`, value: c.name })), 'No campaign'))
const campaign = ref('')
const blank = () => ({ first_name: '', last_name: '', mobile_no: '', email: '', organization: '', job_title: '', notes: '' })
const person = reactive(blank())
const saving = ref(false)
const error = ref('')
const captured = ref([])

async function save() {
	saving.value = true
	error.value = ''
	try {
		const result = await call('ob_revops.marketing.capture.event_capture', { ...person, campaign: campaign.value || null })
		captured.value.unshift({ lead: result.lead, existing: result.existing, name: `${person.first_name} ${person.last_name}`.trim(), at: Date.now() })
		Object.assign(person, blank())
	} catch (e) {
		error.value = e.message
	} finally {
		saving.value = false
	}
}

// Badge scanning: event badges usually carry a vCard or MECARD QR code.
const canScan = typeof window !== 'undefined' && 'BarcodeDetector' in window && !!navigator.mediaDevices
const scanning = ref(false)
const scanMessage = ref('')
const videoRef = ref(null)
let stream = null
let timer = null

async function startScan() {
	scanMessage.value = ''
	try {
		stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
		videoRef.value.srcObject = stream
		await videoRef.value.play()
		scanning.value = true
		const detector = new window.BarcodeDetector({ formats: ['qr_code'] })
		timer = setInterval(async () => {
			const codes = await detector.detect(videoRef.value).catch(() => [])
			if (codes.length) {
				fill(codes[0].rawValue)
				stopScan()
			}
		}, 400)
	} catch {
		scanMessage.value = "Couldn't open the camera. Type the details instead."
		stopScan()
	}
}

function stopScan() {
	clearInterval(timer)
	stream?.getTracks().forEach((t) => t.stop())
	stream = null
	scanning.value = false
}

function fill(text) {
	const found = parseContact(text)
	if (!Object.keys(found).length) {
		scanMessage.value = "That code isn't a contact card."
		return
	}
	Object.assign(person, found)
	scanMessage.value = 'Filled from the badge — check before saving.'
}

function parseContact(text) {
	const out = {}
	const value = (re) => (text.match(re) || [])[1]?.trim()
	if (/^BEGIN:VCARD/i.test(text)) {
		const n = value(/^N:([^\r\n]*)/im)
		if (n) [out.last_name, out.first_name] = n.split(';')
		if (!out.first_name) out.first_name = value(/^FN:([^\r\n]*)/im)
		out.email = value(/^EMAIL[^:]*:([^\r\n]*)/im)
		out.mobile_no = value(/^TEL[^:]*:([^\r\n]*)/im)
		out.organization = value(/^ORG:([^\r\n;]*)/im)
		out.job_title = value(/^TITLE:([^\r\n]*)/im)
	} else if (/^MECARD:/i.test(text)) {
		const n = value(/N:([^;]*)/)
		if (n) [out.last_name, out.first_name] = n.includes(',') ? n.split(',') : ['', n]
		out.email = value(/EMAIL:([^;]*)/)
		out.mobile_no = value(/TEL:([^;]*)/)
		out.organization = value(/ORG:([^;]*)/)
	}
	return Object.fromEntries(Object.entries(out).filter(([, v]) => v))
}

onBeforeUnmount(stopScan)
</script>
