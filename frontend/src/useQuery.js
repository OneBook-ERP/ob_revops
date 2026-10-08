import { reactive, watch } from 'vue'
import { get } from './api'

/** A GET that re-runs when its params change. Late answers to old params are dropped. */
export function useQuery(method, params) {
	const state = reactive({ data: null, error: null, loading: false, loaded: false, reload })
	let ticket = 0

	async function reload() {
		const mine = ++ticket
		state.loading = true
		try {
			const data = await get(method, params())
			if (mine !== ticket) return
			state.data = data
			state.error = null
			state.loaded = true
		} catch (error) {
			if (mine === ticket) state.error = error
		} finally {
			if (mine === ticket) state.loading = false
		}
	}

	watch(params, reload, { immediate: true, deep: true })
	return state
}
