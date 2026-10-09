// Display helpers for the Sales Cycle page. Missing values show as an em dash.

const DASH = '—'
const grouping = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })
const oneDecimal = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 })

export function blank(value) {
	return value === null || value === undefined || value === ''
}

/** ₹ with Indian grouping; lakh (L) and crore (Cr) when compact. */
export function money(value, { compact = true } = {}) {
	if (blank(value)) return DASH
	const abs = Math.abs(value)
	if (compact && abs >= 1e7) return `₹${oneDecimal.format(value / 1e7)} Cr`
	if (compact && abs >= 1e5) return `₹${oneDecimal.format(value / 1e5)} L`
	return `₹${grouping.format(value)}`
}

export function percent(value) {
	return blank(value) ? DASH : `${oneDecimal.format(value)}%`
}

export function date(value) {
	if (blank(value)) return DASH
	const parsed = new Date(String(value).replace(' ', 'T'))
	return parsed.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function daysLabel(days) {
	if (blank(days)) return DASH
	return days === 1 ? '1 day' : `${days} days`
}

/** Time in stage turns amber after a week and red after three. */
export function ageTheme(days) {
	if (days >= 21) return 'red'
	if (days >= 7) return 'orange'
	return 'gray'
}

export const APPROVAL_THEME = { 'Not Needed': 'gray', Pending: 'orange', Approved: 'green', Rejected: 'red' }
