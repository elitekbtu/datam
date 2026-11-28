/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: { ink: '#111111', muted: '#6c6c70', line: '#e9e9eb', mist: '#f5f5f6' },
      fontFamily: {
        sans: ['Arial', 'Helvetica Neue', 'sans-serif'],
        display: ['Georgia', 'Times New Roman', 'serif'],
      },
      boxShadow: { tactile: '0 10px 24px -8px rgba(0,0,0,.18)', panel: '0 24px 60px -12px rgba(0,0,0,.14)' },
      maxWidth: { site: '1480px' },
      transitionTimingFunction: { DEFAULT: 'cubic-bezier(.22,1,.36,1)' },
      transitionDuration: { DEFAULT: '300ms' },
      keyframes: {
        'fade-up': {
          from: { opacity: '0', transform: 'translateY(14px)' },
          to: { opacity: '1', transform: 'none' },
        },
        'fade-down': {
          from: { opacity: '0', transform: 'translateY(-8px)' },
          to: { opacity: '1', transform: 'none' },
        },
        pop: {
          from: { opacity: '0', transform: 'translateY(6px) scale(.97)' },
          to: { opacity: '1', transform: 'none' },
        },
        page: { from: { opacity: '0' }, to: { opacity: '1' } },
      },
      animation: {
        'fade-up': 'fade-up .7s cubic-bezier(.22,1,.36,1) both',
        'fade-down': 'fade-down .3s cubic-bezier(.22,1,.36,1) both',
        pop: 'pop .3s cubic-bezier(.22,1,.36,1) both',
        page: 'page .45s cubic-bezier(.22,1,.36,1) both',
      },
    },
  },
  plugins: [],
}
