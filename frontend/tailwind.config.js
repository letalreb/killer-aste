/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          DEFAULT: '#070b14',
          card: '#0d1526',
          border: '#1e2a44',
          hover: '#14203a',
        },
      },
      boxShadow: { glow: '0 0 0 1px rgba(52,211,153,.25), 0 18px 50px -20px rgba(52,211,153,.45)', card: '0 20px 45px -24px rgba(0,0,0,.85)' },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
