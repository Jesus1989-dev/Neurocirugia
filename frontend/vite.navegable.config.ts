import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
export default defineConfig({ base: './', plugins: [react()], publicDir: false, build: { outDir: 'dist-navegable', assetsInlineLimit: 1e8, cssCodeSplit: false, rollupOptions: { input: 'src/entrada-navegable.ts', output: { format: 'iife', entryFileNames: 'app.js', assetFileNames: 'app.[ext]' } } } })
