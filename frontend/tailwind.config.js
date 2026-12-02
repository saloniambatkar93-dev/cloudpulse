/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#172033',
        mist: '#EDF1F0',
        line: '#D3DBD8',
        muted: '#5E6B73',
        ok: '#1F8A5B',
        fault: '#C8372D',
        warn: '#B7791F',
        steel: '#2B5FA8',
      },
      fontFamily: {
        sans: ['"Instrument Sans"', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'Consolas', 'monospace'],
      },
      borderRadius: { DEFAULT: '6px' },
    },
  },
  plugins: [],
};
