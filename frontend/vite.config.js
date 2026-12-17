import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const BACKEND_TARGET = 'http://127.0.0.1:8000'
const ROOT_DIR = path.dirname(fileURLToPath(import.meta.url))

// Elimina dist/demo al compilar para no incluir el video de demostración en producción
function excludeDemoPlugin() {
  return {
    name: 'exclude-demo',
    closeBundle() {
      fs.rmSync(path.join(ROOT_DIR, 'dist', 'demo'), {
        recursive: true,
        force: true,
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), excludeDemoPlugin()],
  build: {
    // el codigo propio queda sin minificar para poder leerlo en el navegador, el de react va en su propio archivo
    minify: false,
    rolldownOptions: {
      // tres paginas, la del totem, la de estadisticas y la de administracion, que comparten el archivo de react
      input: {
        index: path.join(ROOT_DIR, 'index.html'),
        estadisticas: path.join(ROOT_DIR, 'estadisticas.html'),
        admin: path.join(ROOT_DIR, 'admin.html'),
      },
      output: {
        advancedChunks: {
          groups: [{ name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ }],
        },
      },
    },
  },
  server: {
    proxy: {
      '/api': BACKEND_TARGET,
      '/video': BACKEND_TARGET,
    },
  },
})
