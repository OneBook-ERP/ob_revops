// Display helpers for the marketing pages. Missing numbers show as "—", never 0,
// so hidden spend (no money access) and "not measured yet" don't read as free.

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const plain = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 })

export function money(value) {
	return value === null || value === undefined ? '—' : inr.format(value)
}

export function number(value) {
	return value === null || value === undefined ? '—' : plain.format(value)
}

export function date(value) {
	if (!value) return '—'
	return new Date(String(value).slice(0, 10) + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function dateTime(value) {
	if (!value) return '—'
	return new Date(String(value).replace(' ', 'T')).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function options(values, blank) {
	const list = (values || []).map((v) => (typeof v === 'string' ? { label: v, value: v } : v))
	return blank === undefined ? list : [{ label: blank, value: '' }, ...list]
}

export function readFile(file) {
	return new Promise((resolve, reject) => {
		const reader = new FileReader()
		reader.onload = () => resolve(reader.result)
		reader.onerror = () => reject(new Error("Couldn't read that file."))
		reader.readAsText(file)
	})
}

export const STATUS_THEME = { Planned: 'gray', Live: 'green', Paused: 'orange', Done: 'blue' }
