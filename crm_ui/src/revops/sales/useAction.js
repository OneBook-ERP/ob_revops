import { ref } from 'vue'
import { toast } from 'frappe-ui'
import { call } from '@/revops/api'

/** One server action at a time, with its error as a toast. */
export function useAction(onDone) {
	const running = ref(null)

	async function run(key, method, params, success) {
		running.value = key
		try {
			const result = await call(method, params)
			if (success) toast.success(success)
			await onDone?.(result)
			return result
		} catch (error) {
			toast.error(error.message)
		} finally {
			running.value = null
		}
	}

	return { running, run }
}
