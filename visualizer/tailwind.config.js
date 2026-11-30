/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Space Grotesk"', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        sans: ['"IBM Plex Sans"', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'Menlo', 'Monaco', 'Courier New', 'monospace'],
      },
      colors: {
        canvas: '#F7F6F2',
        ink: '#14171A',
        cobalt: '#0F52BA',
        brand: {
          emerald: '#15803D',
          amber: '#B45309',
          rose: '#BE123C',
          indigo: '#0F52BA',
        }
      }
    },
  },
  plugins: [],
}
