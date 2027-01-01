/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          DEFAULT: '#f4f7f5',
          card: '#ffffff',
          border: '#dbe5df',
          hover: '#eef5f1',
        },
      },
      boxShadow: {
        glow: '0 0 0 1px rgba(5,150,105,.18), 0 18px 40px -18px rgba(5,150,105,.35)',
        card: '0 1px 2px rgba(15,42,32,.05), 0 16px 36px -24px rgba(15,42,32,.28)',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
