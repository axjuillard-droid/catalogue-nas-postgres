/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: '#0b0d14',
        bg2: '#111420',
        bg3: '#171b2d',
        surface: 'rgba(255,255,255,0.04)',
        surface2: 'rgba(255,255,255,0.08)',
        border: 'rgba(255,255,255,0.08)',
        border2: 'rgba(255,255,255,0.14)',
        accent: '#6c8fff',
        accent2: '#a78bfa',
        success: '#34d399',
        warn: '#fbbf24',
        danger: '#f87171',
        text: '#e2e8f0',
        text2: '#94a3b8',
        text3: '#64748b',
      },
      fontFamily: {
        inter: ['Inter', 'sans-serif'],
        jetbrains: ['JetBrains Mono', 'monospace'],
      },
      borderRadius: {
        radius: '12px',
        'radius-lg': '20px',
      },
      boxShadow: {
        custom: '0 8px 32px rgba(0,0,0,0.4)',
        glow: '0 0 30px rgba(108, 143, 255, 0.15)',
      }
    },
  },
  plugins: [],
}
