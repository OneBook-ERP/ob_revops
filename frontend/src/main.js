import './index.css'
import { createApp } from 'vue'
import { FrappeUI } from 'frappe-ui'
import App from './App.vue'
import router from './router'

createApp(App).use(FrappeUI).use(router).mount('#app')
