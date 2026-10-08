import { parseDate } from './dates'

export const MIN_DURATION = 15

export function minutesOfDay(date) {
	return date.getHours() * 60 + date.getMinutes()
}

export function atMinutes(isoDate, minutes) {
	const date = parseDate(isoDate)
	date.setHours(Math.floor(minutes / 60), minutes % 60, 0, 0)
	return date
}

export function blockDuration(block) {
	const start = parseDate(block.from_time)
	const end = parseDate(block.to_time)
	return Math.max(MIN_DURATION, Math.round((end - start) / 60000))
}

export function formatDuration(minutes) {
	const hours = Math.floor(minutes / 60)
	const rest = Math.round(minutes % 60)
	if (!hours) return `${rest}m`
	return rest ? `${hours}h ${rest}m` : `${hours}h`
}

export function clockLabel(minutes) {
	return new Date(2000, 0, 1, Math.floor(minutes / 60), minutes % 60).toLocaleTimeString(undefined, {
		hour: 'numeric',
		minute: '2-digit',
	})
}
