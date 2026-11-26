// Onebook booking pages: pick a day and time in your own time zone, then your details.
// The server speaks UTC (sales.booking_page); everything shown here is in the
// visitor's zone. Inside an iframe the brand panel hides and the page tells the
// parent its height ("onebook-booking-height") so the website can size the frame.
;(() => {
	const root = document.querySelector('[data-ob-booking]')
	if (!root) return
	const cfg = JSON.parse(root.dataset.obBooking)
	const api = 'ob_revops.sales.booking_page.'
	const params = new URLSearchParams(location.search)
	const $ = (sel) => root.querySelector(sel)
	const state = { tz: Intl.DateTimeFormat().resolvedOptions().timeZone || cfg.siteTz, days: [], day: null, slot: null }

	// Brand panel off inside an iframe or with ?embed=1.
	if (window.self !== window.top || params.get('embed') === '1') document.body.classList.add('ob-embed')
	if (window.self !== window.top && 'ResizeObserver' in window) {
		// The card's own height: the document's scroll height is never smaller than the
		// frame, so the frame could grow but never shrink back after the form.
		new ResizeObserver(() =>
			window.parent.postMessage({ type: 'onebook-booking-height', height: Math.ceil(root.getBoundingClientRect().height) + 2 }, '*'),
		).observe(root)
	}

	async function call(method, args, post) {
		const url = `/api/method/${api}${method}`
		const res = post
			? await fetch(url, {
					method: 'POST',
					headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': cfg.csrf || '' },
					body: JSON.stringify(args),
				})
			: await fetch(`${url}?${new URLSearchParams(args)}`)
		const body = await res.json().catch(() => ({}))
		if (!res.ok) throw new Error(serverMessage(body) || 'Something went wrong. Please try again.')
		return body.message
	}
	function serverMessage(body) {
		try {
			const messages = JSON.parse(body._server_messages || '[]')
			return messages.map((m) => JSON.parse(m).message).join(' ')
		} catch {
			return body.exception ? body.exception.split(':').slice(1).join(':').trim() : ''
		}
	}

	const fmt = (iso, opts) => new Intl.DateTimeFormat(undefined, { timeZone: state.tz, ...opts }).format(new Date(iso))
	const timeOf = (iso) => fmt(iso, { hour: '2-digit', minute: '2-digit' })
	const longDate = (iso) => fmt(iso, { weekday: 'long', day: 'numeric', month: 'long' })
	const localDay = (iso) => new Intl.DateTimeFormat('en-CA', { timeZone: state.tz }).format(new Date(iso))

	// Slots grouped by the visitor's own calendar day (a late-evening IST slot is the next day elsewhere).
	function groupByLocalDay(days) {
		const map = new Map()
		for (const d of days) for (const iso of d.slots) {
			const key = localDay(iso)
			if (!map.has(key)) map.set(key, [])
			map.get(key).push(iso)
		}
		return [...map.entries()].map(([date, slots]) => ({ date, slots: slots.sort() }))
	}

	function renderZones() {
		const select = $('[data-tz]')
		if (!select) return
		const zones = (Intl.supportedValuesOf && Intl.supportedValuesOf('timeZone')) || [state.tz, cfg.siteTz]
		if (!zones.includes(state.tz)) zones.unshift(state.tz)
		select.innerHTML = zones.map((z) => `<option ${z === state.tz ? 'selected' : ''}>${z}</option>`).join('')
		select.onchange = () => {
			state.tz = select.value
			state.slot = null
			renderPicker()
		}
	}

	function renderPicker() {
		const days = groupByLocalDay(state.days)
		const dayBox = $('[data-days]')
		const timeBox = $('[data-times]')
		if (!days.length) {
			$('[data-pick]').hidden = true
			$('[data-none]').hidden = false
			return
		}
		if (!state.day || !days.some((d) => d.date === state.day)) state.day = days[0].date
		dayBox.innerHTML = days
			.map((d) => {
				const iso = d.slots[0]
				return `<button type="button" class="ob-chip ob-day ${d.date === state.day ? 'on' : ''}" data-day="${d.date}">
					<small>${fmt(iso, { weekday: 'short' })}</small>${fmt(iso, { day: 'numeric' })} ${fmt(iso, { month: 'short' })}</button>`
			})
			.join('')
		const today = days.find((d) => d.date === state.day)
		timeBox.innerHTML = today.slots
			.map((iso) => `<button type="button" class="ob-chip ${iso === state.slot ? 'on' : ''}" data-slot="${iso}">${timeOf(iso)}</button>`)
			.join('')
		dayBox.querySelectorAll('[data-day]').forEach((b) => (b.onclick = () => ((state.day = b.dataset.day), (state.slot = null), renderPicker())))
		timeBox.querySelectorAll('[data-slot]').forEach((b) => (b.onclick = () => pick(b.dataset.slot)))
	}

	function show(step) {
		root.querySelectorAll('[data-step]').forEach((el) => (el.hidden = el.dataset.step !== step))
	}

	// ---- Booking page -------------------------------------------------------
	async function startBook() {
		try {
			const page = await call('get_page', { slug: cfg.slug, ...(params.get('k') ? { k: params.get('k') } : {}) })
			if (!page.open) return show('closed')
			state.days = page.days
			renderZones()
			renderPicker()
			show('pick')
		} catch (e) {
			$('[data-load-error]').textContent = e.message
			show('error')
		}
	}

	function pick(iso) {
		state.slot = iso
		if (cfg.mode === 'manage') return confirmMove()
		$('[data-picked]').textContent = `${longDate(iso)}, ${timeOf(iso)}`
		show('details')
		$('input[name=name]').focus()
	}

	function touch() {
		const t = {}
		for (const key of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'gclid', 'fbclid', 'li_fat_id']) {
			if (params.get(key)) t[key] = params.get(key)
		}
		t.landing_page = location.href.split('#')[0]
		if (document.referrer) t.referrer = document.referrer
		t.at = new Date().toISOString()
		return t
	}

	async function submitBooking(event) {
		event.preventDefault()
		const form = event.target
		const data = Object.fromEntries(new FormData(form))
		const button = form.querySelector('button[type=submit]')
		const error = $('[data-form-error]')
		error.hidden = true
		button.disabled = true
		try {
			const result = await call(
				'book',
				{
					slug: cfg.slug,
					start: state.slot,
					name: data.name,
					email: data.email,
					mobile: data.mobile,
					company: data.company,
					consent: data.consent ? 1 : 0,
					time_zone: state.tz,
					website: data.website || '',
					answers: { staff_size: data.staff_size, current_system: data.current_system, notes: data.notes },
					touch: touch(),
					...(params.get('k') ? { k: params.get('k') } : {}),
				},
				true,
			)
			done(result)
		} catch (e) {
			error.textContent = e.message
			error.hidden = false
			if (/taken/i.test(e.message)) {
				state.slot = null
				await startBook()
				show('pick')
			}
		} finally {
			button.disabled = false
		}
	}

	function done(result) {
		const iso = result.start
		$('[data-done-when]').textContent = `${longDate(iso)}, ${timeOf(iso)} (${state.tz})`
		const end = new Date(new Date(iso).getTime() + cfg.minutes * 60000)
		const stamp = (d) => d.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
		const google = new URL('https://calendar.google.com/calendar/render')
		google.search = new URLSearchParams({
			action: 'TEMPLATE',
			text: `${cfg.title} with Onebook`,
			dates: `${stamp(new Date(iso))}/${stamp(end)}`,
			details: result.meet_link || '',
		})
		$('[data-google]').href = google.toString()
		$('[data-ics]').onclick = async () => {
			const text = await call('invite', { t: result.booking })
			const link = Object.assign(document.createElement('a'), {
				href: URL.createObjectURL(new Blob([text], { type: 'text/calendar' })),
				download: 'onebook-invite.ics',
			})
			link.click()
		}
		show('done')
	}

	// ---- Manage page ---------------------------------------------------------
	let manage = null
	async function startManage() {
		try {
			manage = await call('get_manage', { t: params.get('t') || '' })
		} catch (e) {
			$('[data-load-error]').textContent = e.message
			return show('error')
		}
		if (manage.time_zone) state.tz = manage.time_zone
		$('[data-title]').textContent = manage.title
		$('[data-when]').textContent = `${longDate(manage.start)}, ${timeOf(manage.start)} (${state.tz})`
		$('[data-host]').textContent = manage.host
		if (manage.status === 'Cancelled') return show('cancelled')
		if (!['Booked', 'Rescheduled'].includes(manage.status)) return show('over')
		state.days = manage.days
		show('overview')
	}

	async function confirmMove() {
		$('[data-move-to]').textContent = `${longDate(state.slot)}, ${timeOf(state.slot)}`
		show('confirm-move')
	}

	async function doMove() {
		const error = $('[data-move-error]')
		error.hidden = true
		try {
			const result = await call('reschedule', { t: params.get('t'), start: state.slot }, true)
			$('[data-moved-when]').textContent = `${longDate(result.start)}, ${timeOf(result.start)} (${state.tz})`
			show('moved')
		} catch (e) {
			error.textContent = e.message
			error.hidden = false
		}
	}

	async function doCancel() {
		const reason = $('[data-reason]').value
		try {
			await call('cancel', { t: params.get('t'), reason }, true)
			show('cancelled')
		} catch (e) {
			$('[data-cancel-error]').textContent = e.message
			$('[data-cancel-error]').hidden = false
		}
	}

	// ---- Wire up ----------------------------------------------------------------
	root.addEventListener('click', (event) => {
		const action = event.target.closest('[data-action]')?.dataset.action
		if (action === 'back') show('pick')
		if (action === 'retry') cfg.mode === 'manage' ? startManage() : startBook()
		if (action === 'reschedule') (renderZones(), renderPicker(), show('pick'))
		if (action === 'move') doMove()
		if (action === 'ask-cancel') show('ask-cancel')
		if (action === 'cancel') doCancel()
		if (action === 'overview') show('overview')
	})
	$('[data-form]')?.addEventListener('submit', submitBooking)
	cfg.mode === 'manage' ? startManage() : startBook()
})()
