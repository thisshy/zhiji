import { createApp } from 'vue'
import App from './App.vue'
import './style.css'
import './finish.css'
import './movement.css'
import { installMotion } from './motion'
const app = createApp(App)
installMotion(app)
app.mount('#app')
if (import.meta.env.MODE !== 'android' && 'serviceWorker' in navigator && window.isSecureContext)
  navigator.serviceWorker.register('/sw.js').catch(() => {})
