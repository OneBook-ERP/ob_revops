// Server datetimes arrive as "YYYY-MM-DD HH:mm:ss" in site time, which is the
// time the people using this page live in, so they are read as local time.

const DAY_MS = 24 * 60 * 60 * 1000

export function parseDate(value) {
	if (!value) return null
	if (value instanceof Date) return value
	const [datePart, timePart = '00:00:00'] = String(value).split(/[ T]/)
	const [year, month, day] = datePart.split('-').map(Number)
	const [hour = 0, minute = 0, second = 0] = timePart.split(':').map(Number)
	return new Date(year, month - 1, day, hour, minute, second)
}

export function toISODate(date) {
	const pad = (n) => String(n).padStart(2, '0')
	return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function toISODateTime(date) {
	const pad = (n) => String(n).padStart(2, '0')
	return `${toISODate(date)} ${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}

export function todayISO() {
	return toISODate(new Date())
}

export function addDays(isoDate, days) {
	const date = parseDate(isoDate)
	date.setDate(date.getDate() + days)
	return toISODate(date)
}

export function formatDate(value, options = { day: 'numeric', month: 'short' }) {
	const date = parseDate(value)
	return date ? date.toLocaleDateString(undefined, options) : ''
}

export function formatTime(value) {
	const date = parseDate(value)
	return date ? date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : ''
}

/** How a date reads on a card relative to the day being viewed. */
export function dueInfo(value, viewedDay) {
	if (!value) return null
	const diff = Math.round((parseDate(String(value).slice(0, 10)) - parseDate(viewedDay)) / DAY_MS)
	if (diff < 0) return { label: diff === -1 ? '1 day late' : `${-diff} days late`, tone: 'red' }
	if (diff === 0) return { label: 'Today', tone: 'amber' }
	if (diff === 1) return { label: 'Tomorrow', tone: 'amber' }
	return { label: formatDate(value), tone: 'gray' }
}
