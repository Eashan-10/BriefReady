/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#f6f5f4',
        ink: '#1f1e1c',
        charcoal: '#31302e',
        muted: '#615d59',
        hairline: '#e6e6e6',
        primary: '#0075de',
        indigo: '#213183',
      },
      boxShadow: {
        soft: '0 0.175px 1px rgba(0,0,0,.01), 0 .8px 2.9px rgba(0,0,0,.02), 0 2px 7.8px rgba(0,0,0,.027), 0 4px 18px rgba(0,0,0,.04)',
      },
      letterSpacing: {
        display: '-2.125px',
      },
    },
  },
  plugins: [],
};
