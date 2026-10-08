// Display helpers shared by the marketing cycle's components.

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const count = new Intl.NumberFormat('en-IN')

export function money(value) {
	return value === null || value === undefined ? '—' : inr.format(value)
}

export function number(value) {
	return value === null || value === undefined ? '—' : count.format(value)
}

export function ofTarget(value, target) {
	return target ? `${number(value)} / ${number(target)}` : number(value)
}

export function dateTime(value) {
	if (!value) return '—'
	return new Date(String(value).replace(' ', 'T')).toLocaleString('en-IN', {
		day: 'numeric',
		month: 'short',
		hour: 'numeric',
		minute: '2-digit',
	})
}

export function date(value) {
	if (!value) return '—'
	return new Date(`${value}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

// Cell states from the board API: done / active / attention / todo.
export const STATE_DOT = {
	done: 'bg-surface-green-5',
	active: 'bg-surface-blue-5',
	attention: 'bg-surface-red-5',
	todo: 'bg-surface-gray-4',
}

export const SLA_THEME = { Pending: 'orange', Met: 'green', Breached: 'red' }

export const PACE_THEME = { 'On pace': 'green', 'Over pace': 'red', 'Under pace': 'orange' }
