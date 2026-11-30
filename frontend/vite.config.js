import {defineConfig} from 'vite'; import react from '@vitejs/plugin-react'
export default defineConfig({plugins:[react()],server:{proxy:{'/api':process.env.API||'http://localhost:5000','/socket.io':{target:process.env.API||'http://localhost:5000',ws:true}}}})
