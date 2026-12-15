import { defineStore } from 'pinia'
import piniaPersistConfig from '@/stores/helper/persist'
import type { ThemeState } from '@/stores/interface'

export const palettes = [
  { name: 'Forest', accent: '#3b7256', highlight: '#d6f56e', rail: '#172720', tint: '#e8eedc' },
  { name: 'Ocean', accent: '#206599', highlight: '#9cd9ff', rail: '#152937', tint: '#dfedf7' },
  { name: 'Iris', accent: '#7051ac', highlight: '#d8c1ff', rail: '#29213d', tint: '#ece6fb' },
  { name: 'Sunset', accent: '#aa472c', highlight: '#ffbe96', rail: '#36201e', tint: '#fae6d8' },
]
export const fonts = [
  { name: 'Sans serif', family: "Inter, 'Segoe UI', Arial, sans-serif" },
  { name: 'System', family: 'system-ui, sans-serif' },
  { name: 'Serif', family: "Georgia, 'Times New Roman', serif" },
  { name: 'Monospace', family: "Consolas, 'Courier New', monospace" },
]
export const themeStore = defineStore({
  id: 'themeStore',
  state: (): ThemeState => ({
    isDark: false, palette: 'Forest', font: 'Sans serif', fontSize: 16,
  }),
  actions: {
    setDark(value: boolean) { this.isDark = value },
  },
  persist: piniaPersistConfig('ThemeStore'),
})

export function applyAppearance() {
  const theme = themeStore()
  watchEffect(() => {
    const root = document.documentElement
    const mode = theme.isDark ? 'dark' : 'light'
    root.classList.toggle('dark', theme.isDark)
    root.classList.toggle('light', !theme.isDark)
    root.style.colorScheme = mode
    const palette = palettes.find(p => p.name === theme.palette) || palettes[0]
    const font = fonts.find(f => f.name === theme.font) || fonts[0]
    root.style.fontSize = Math.max(14, Math.min(20, Number(theme.fontSize) || 16)) + 'px'
    root.style.setProperty('--app-font', font.family)
    for (const key of ['rail', 'highlight', 'accent', 'tint'] as const)
      root.style.setProperty('--' + key, palette[key])
    const color = theme.isDark ? palette.highlight : palette.accent
    root.style.setProperty('--primary', color)
    root.style.setProperty('--el-color-primary', color)
    root.style.setProperty('--ink', theme.isDark ? '#f2f4ef' : '#19261e')
    root.style.setProperty('--subtle', theme.isDark ? '#b9c4bb' : '#5c695f')
  })
}
