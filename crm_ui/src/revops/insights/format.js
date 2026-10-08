// Display rules for Insights. A missing number shows as an em dash, never as 0.

const DASH = '—'
const grouping = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })
const oneDecimal = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 })

export function isBlank(value) {
	return value === null || value === undefined || Number.isNaN(value)
}

export function num(value) {
	return isBlank(value) ? DASH : oneDecimal.format(value)
}

/** ₹ with Indian grouping; large sums as lakh (L) or crore (Cr). */
export function inr(value, { compact = true } = {}) {
	if (isBlank(value)) return DASH
	const abs = Math.abs(value)
	if (compact && abs >= 1e7) return `₹${oneDecimal.format(value / 1e7)} Cr`
	if (compact && abs >= 1e5) return `₹${oneDecimal.format(value / 1e5)} L`
	return `₹${grouping.format(value)}`
}

export function pct(value) {
	return isBlank(value) ? DASH : `${oneDecimal.format(value * 100)}%`
}

export function days(value) {
	return isBlank(value) ? DASH : `${oneDecimal.format(value)} d`
}

export function hours(value) {
	return isBlank(value) ? DASH : `${oneDecimal.format(value)} h`
}

export function times(value) {
	return isBlank(value) ? DASH : `${oneDecimal.format(value)}×`
}

export function months(value) {
	return isBlank(value) ? DASH : `${oneDecimal.format(value)} mo`
}

export const FORMATS = { num, inr, pct, days, hours, times, months, text: (v) => (isBlank(v) || v === '' ? DASH : String(v)) }
