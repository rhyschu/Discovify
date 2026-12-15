<script setup lang="ts">
import { fonts, palettes, themeStore } from '@/stores/modules/theme'
const theme = themeStore()
</script>

<template>
  <section class="settings-page">
    <div class="settings-top">
      <h1>Settings</h1>
      <button class="secondary-button" @click="theme.$reset()">Restore defaults</button>
    </div>
    <p>Appearance changes are saved on this device.</p>
    <div class="appearance">
      <div>
        <h2>Display</h2>
        <div class="choices">
          <button v-for="dark in [false,true]" :key="String(dark)" :aria-pressed="theme.isDark === dark"
            @click="theme.isDark = dark">{{ dark ? 'Dark' : 'Light' }}</button>
        </div>
      </div>
      <div>
        <h2>Color theme</h2>
        <div class="choices">
          <button v-for="p in palettes" :key="p.name" :aria-pressed="p.name === theme.palette"
            @click="theme.palette = p.name"><i :style="{background: p.accent, borderColor:p.highlight}"></i>{{ p.name }}</button>
        </div>
      </div>
      <div>
        <h2>Font</h2>
        <div class="choices">
          <button v-for="f in fonts" :key="f.name" :style="{fontFamily:f.family}" :aria-pressed="theme.font === f.name"
            @click="theme.font = f.name">{{ f.name }}</button>
        </div>
      </div>
      <div>
        <h2>Text size</h2>
        <div class="sizing">
          <span style="font-size:14px">A</span>
          <input type="range" min="14" max="20" step="1" v-model.number="theme.fontSize" aria-label="Text size" />
          <span style="font-size:20px">A</span>
          <output>{{ theme.fontSize }} px</output>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.settings-page {max-width:960px;padding:clamp(1rem,4vw,3rem);color:var(--ink)}
.settings-top,.choices,.sizing {display:flex;gap:.75rem;align-items:center;flex-wrap:wrap}
.settings-top {justify-content:space-between}
h1 {font-size:2rem;font-weight:700;letter-spacing:-.04em}
h2 {font-size:1rem;font-weight:600}
p {color:var(--subtle);font-size:.92rem;margin:.25rem 0 1.6rem}
.appearance {border-block:1px solid hsl(var(--border))}
.appearance>div {display:grid;grid-template-columns: minmax(8rem,24%) 1fr;gap:.8rem;align-items:center;padding:1.55rem 0}
.appearance>div+div {border-top:1px solid hsl(var(--border))}
.choices button {display:inline-flex;gap:.5rem;align-items:center;padding:.6rem .85rem;border:1px solid hsl(var(--border));border-radius:.75rem;font-size:.9rem}
.choices i {width:1.2rem;height:1.2rem;border-radius:50%;border:4px solid}
.choices button:hover,.choices button[aria-pressed=true] {border-color:var(--primary)}
.choices button[aria-pressed=true] {background:color-mix(in srgb,var(--primary) 10%,transparent);box-shadow:0 0 0 1px var(--primary)}
input {accent-color:var(--primary);flex:1;max-width:22rem}
output {font-size:.875rem;min-width:3rem;text-align:end;color:var(--subtle)}
@media(max-width:900px){.appearance>div{grid-template-columns:1fr}}
</style>
