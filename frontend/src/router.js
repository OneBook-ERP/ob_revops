import { createRouter, createWebHistory } from 'vue-router'

export default createRouter({
	history: createWebHistory('/revops'),
	routes: [
		{ path: '/', redirect: '/my-day' },
		{ path: '/my-day', name: 'MyDay', component: () => import('@/pages/MyDay.vue') },
		{ path: '/:pathMatch(.*)*', redirect: '/my-day' },
	],
})
