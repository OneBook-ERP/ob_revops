// Every server call: /api/v2/method/<dotted.path>, result read from `data`,
// failures thrown as ApiError carrying the server's own message.

export class ApiError extends Error {
	constructor(message, { type, status } = {}) {
		super(message)
		this.name = 'ApiError'
		this.type = type
		this.status = status
	}
}

export function get(method, params = {}) {
	const query = encodeParams(params)
	return request(`/api/v2/method/${method}${query ? `?${query}` : ''}`, { method: 'GET' })
}

export function call(method, params = {}) {
	return request(`/api/v2/method/${method}`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(params),
	})
}

async function request(url, init) {
	let response
	try {
		response = await fetch(url, {
			credentials: 'same-origin',
			...init,
			headers: { Accept: 'application/json', ...csrfHeader(), ...init.headers },
		})
	} catch {
		throw new ApiError("Can't reach the server. Check your connection and try again.")
	}
	const body = await response.json().catch(() => ({}))
	if (!response.ok || body.errors) {
		const first = body.errors?.[0]
		throw new ApiError(first?.message ? stripTags(first.message) : fallbackMessage(response.status), {
			type: first?.type,
			status: response.status,
		})
	}
	return body.data
}

function fallbackMessage(status) {
	if (status === 403) return "You don't have permission to do that."
	return 'Something went wrong. Try again.'
}

function stripTags(text) {
	return String(text).replace(/<[^>]*>/g, '')
}

function csrfHeader() {
	const token = window.csrf_token
	return token && token !== '{{ csrf_token }}' ? { 'X-Frappe-CSRF-Token': token } : {}
}

function encodeParams(params) {
	const search = new URLSearchParams()
	for (const [key, value] of Object.entries(params || {})) {
		if (value === undefined || value === null || value === '') continue
		search.set(key, typeof value === 'object' ? JSON.stringify(value) : String(value))
	}
	return search.toString()
}
