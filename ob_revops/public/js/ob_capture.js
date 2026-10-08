/*
 * OneBook lead capture for onebook.app.
 *
 * Include on every page:
 *   <script src="https://<crm-host>/assets/ob_revops/js/ob_capture.js"
 *           data-endpoint="https://<crm-host>" defer></script>
 *
 * - Keeps the first touch (UTMs, click ids, landing page, referrer) in a 90-day
 *   cookie, set once and never overwritten, so a lead converting weeks later is
 *   still credited to how they first found us. The current visit is the last touch.
 * - Forms marked <form data-ob-offer="Process Audit"> post to the CRM: fields
 *   named first_name, last_name, email, mobile_no, organization, job_title,
 *   website, heard_about_us, message, consent (checkbox). A hidden input named
 *   "nickname" is the bot trap; leave it empty and hidden.
 * - Links or buttons with data-ob-whatsapp open WhatsApp with a reference that
 *   ties the chat back to this visit.
 *
 * The CRM site needs onebook.app in site_config "allow_cors".
 */
;(function () {
	var COOKIE_FIRST = 'ob_first_touch'
	var COOKIE_DAYS = 90
	var KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term', 'gclid', 'fbclid', 'li_fat_id']
	var FIELDS = ['first_name', 'last_name', 'email', 'mobile_no', 'organization', 'job_title', 'website', 'heard_about_us', 'message', 'nickname']

	var script = document.currentScript
	var endpoint = ((script && script.getAttribute('data-endpoint')) || '').replace(/\/$/, '')

	function readCookie(name) {
		var match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'))
		if (!match) return null
		try {
			return JSON.parse(decodeURIComponent(match[1]))
		} catch (e) {
			return null
		}
	}

	function writeCookie(name, value, days) {
		var expires = new Date(Date.now() + days * 864e5).toUTCString()
		document.cookie =
			name + '=' + encodeURIComponent(JSON.stringify(value)) + '; expires=' + expires + '; path=/; SameSite=Lax' +
			(location.protocol === 'https:' ? '; Secure' : '')
	}

	function currentTouch() {
		var params = new URLSearchParams(location.search)
		var touch = {}
		KEYS.forEach(function (key) {
			var value = params.get(key)
			if (value) touch[key] = value.slice(0, 200)
		})
		touch.landing_page = (location.origin + location.pathname).slice(0, 500)
		// A referrer from our own site is navigation, not a source.
		if (document.referrer && document.referrer.indexOf(location.host) === -1) touch.referrer = document.referrer.slice(0, 500)
		touch.at = new Date().toISOString()
		return touch
	}

	// Last touch: the session's entry, so moving between pages doesn't erase the UTMs.
	var last = null
	try {
		last = JSON.parse(sessionStorage.getItem('ob_last_touch') || 'null')
	} catch (e) {}
	var now = currentTouch()
	var arrivedWithTags = KEYS.some(function (k) {
		return now[k]
	})
	if (!last || arrivedWithTags) {
		last = now
		try {
			sessionStorage.setItem('ob_last_touch', JSON.stringify(last))
		} catch (e) {}
	}
	if (!readCookie(COOKIE_FIRST)) writeCookie(COOKIE_FIRST, now, COOKIE_DAYS)

	function post(method, body) {
		return fetch(endpoint + '/api/method/ob_revops.marketing.capture.' + method, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
			body: JSON.stringify(body),
		}).then(function (response) {
			return response.json().then(function (data) {
				if (!response.ok) {
					var message = 'Something went wrong. Please try again.'
					try {
						message = JSON.parse(JSON.parse(data._server_messages)[0]).message || message
					} catch (e) {}
					throw new Error(message)
				}
				return data.message
			})
		})
	}

	function onSubmit(event) {
		var form = event.target
		event.preventDefault()
		var body = { offer: form.getAttribute('data-ob-offer') || '', touch: last, first_touch: readCookie(COOKIE_FIRST) || last }
		FIELDS.forEach(function (name) {
			var input = form.elements[name]
			if (input && input.value) body[name] = input.value
		})
		var consent = form.elements.consent
		body.consent = consent && consent.checked ? 1 : 0
		var wording = form.querySelector('[data-ob-consent-text]')
		body.consent_text = wording ? wording.textContent.trim() : ''
		var status = form.querySelector('[data-ob-status]')
		var button = form.querySelector('[type=submit]')
		if (button) button.disabled = true
		post('submit_lead', body)
			.then(function () {
				form.dispatchEvent(new CustomEvent('ob:submitted', { bubbles: true }))
				if (status) status.textContent = form.getAttribute('data-ob-thanks') || "Thanks! We'll be in touch shortly."
				form.reset()
			})
			.catch(function (error) {
				if (status) status.textContent = error.message
			})
			.finally(function () {
				if (button) button.disabled = false
			})
	}

	function onWhatsApp(event) {
		event.preventDefault()
		var target = event.currentTarget
		// Open the window inside the click so pop-up blockers allow it.
		var win = window.open('', '_blank')
		post('whatsapp_click', { touch: last, page: location.href })
			.then(function (result) {
				if (win) win.location = result.url
				else location.href = result.url
			})
			.catch(function () {
				var fallback = target.getAttribute('href')
				if (fallback && win) win.location = fallback
			})
	}

	function bind() {
		document.querySelectorAll('form[data-ob-offer]').forEach(function (form) {
			form.addEventListener('submit', onSubmit)
		})
		document.querySelectorAll('[data-ob-whatsapp]').forEach(function (el) {
			el.addEventListener('click', onWhatsApp)
		})
	}

	if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind)
	else bind()

	window.OneBookCapture = { firstTouch: function () { return readCookie(COOKIE_FIRST) }, lastTouch: function () { return last }, submit: post.bind(null, 'submit_lead') }
})()
