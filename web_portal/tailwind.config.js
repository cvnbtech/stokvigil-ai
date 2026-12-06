/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        darkBg: '#0E0D0C',
        cardBg: 'rgba(24, 21, 19, 0.62)',
        cardBorder: 'rgba(255, 240, 220, 0.14)',
        amberAccent: '#F97316',
        goldAccent: '#FACC15',
        emeraldAccent: '#34D399',
        roseAccent: '#FB7185',
        ivoryText: '#FAF7F2',
      },
    },
  },
  plugins: [],
};
