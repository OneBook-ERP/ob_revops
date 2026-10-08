import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

export default defineConfig(async () => {
	const { default: frappeui } = await import('frappe-ui/vite')
	return {
		plugins: [
			frappeui({
				frappeProxy: true,
				jinjaBootData: true,
				buildConfig: {
					outDir: '../ob_revops/public/frontend',
					indexHtmlPath: '../ob_revops/www/revops.html',
					emptyOutDir: true,
				},
			}),
			vue(),
		],
		resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
	}
})
