// The task area's vocabulary on the client; matches ob_revops/tasks/constants.py.

export const OUTCOMES = ['Connected', 'No Answer', 'Call Back', 'Not Interested', 'Done']
export const TASK_TYPES = ['Call', 'Email', 'WhatsApp', 'Meeting', 'Demo', 'Proposal', 'Follow-up', 'Other']
export const REPEATS = ['Daily', 'Weekly', 'Monthly', 'Quarterly']

export const asOptions = (values, empty) => [
	...(empty ? [{ label: empty, value: '' }] : []),
	...values.map((value) => (typeof value === 'object' ? value : { label: value, value })),
]

/** Booked against capacity as a share and a tone for the bar. */
export function load(booked, capacity) {
	if (!capacity) return { share: booked ? 1 : 0, tone: booked ? 'bg-surface-amber-3' : 'bg-surface-gray-3' }
	const share = booked / capacity
	const tone = share > 1 ? 'bg-surface-red-5' : share >= 0.8 ? 'bg-surface-amber-3' : 'bg-surface-green-3'
	return { share: Math.min(share, 1), tone }
}
