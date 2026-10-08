import { onBeforeUnmount, reactive, ref } from 'vue'
import { MIN_DURATION } from '@/revops/design/schedule'

const STEP = 15

/**
 * Dragging a block's trailing edge changes how long the work took.
 *
 * The two timelines differ only in which way a block grows and what a block is,
 * so each passes its axis, how many minutes a pixel is worth, and how to save.
 * While the pointer is down the block redraws from `preview`; `save` runs once,
 * on release.
 */
export function useBlockResize({ axis = 'y', minutesPerPixel, save }) {
	const preview = ref(null)
	let drag = null

	function pointerPosition(event) {
		return axis === 'x' ? event.clientX : event.clientY
	}

	function start(event, { id, startMin, endMin, item }) {
		drag = { id, startMin, endMin, item, origin: pointerPosition(event) }
		preview.value = { id, endMin }
		window.addEventListener('pointermove', onMove)
		window.addEventListener('pointerup', onRelease, { once: true })
		// A pointer that never comes back up — released outside the window, or
		// taken over by the browser — would otherwise leave the drag stuck on.
		window.addEventListener('pointercancel', onRelease, { once: true })
		window.addEventListener('blur', onRelease, { once: true })
	}

	function onMove(event) {
		if (!drag) return
		const minutes = (pointerPosition(event) - drag.origin) * minutesPerPixel()
		const endMin = Math.round((drag.endMin + minutes) / STEP) * STEP
		preview.value = {
			id: drag.id,
			endMin: Math.min(24 * 60, Math.max(drag.startMin + MIN_DURATION, endMin)),
		}
	}

	async function onRelease() {
		window.removeEventListener('pointermove', onMove)
		window.removeEventListener('pointerup', onRelease)
		window.removeEventListener('pointercancel', onRelease)
		window.removeEventListener('blur', onRelease)
		const finished = drag
		const target = preview.value
		drag = null
		preview.value = null
		if (!finished || !target || target.endMin === finished.endMin) return
		await save({ item: finished.item, startMin: finished.startMin, endMin: target.endMin })
	}

	onBeforeUnmount(() => {
		window.removeEventListener('pointermove', onMove)
		window.removeEventListener('pointerup', onRelease)
		window.removeEventListener('pointercancel', onRelease)
		window.removeEventListener('blur', onRelease)
	})

	// reactive() so `preview` reads as a value in both script and template,
	// the way useQuery's state does.
	return reactive({ preview, start })
}
