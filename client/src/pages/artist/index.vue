<script setup lang="ts">
import { artistTypes } from '@/utils/enum'
import { getAllArtists, getCountries } from '@/api/system'

type Artist = { artistId: number; artistName: string; avatar: string; area?: string; gender?: number }
const artists = ref<Artist[]>([])
const countries = ref<string[]>([])
const country = ref('')
const type = ref<number | null>(null)
const search = ref('')
const page = ref(1)
const size = ref(12)
const total = ref(0)
const loading = ref(true)
const failed = ref(false)
const results = ref<HTMLElement>()
let pending = 0
let timer: ReturnType<typeof setTimeout>

function reset() {
  type.value = null
  country.value = search.value = ''
  page.value = 1
}

async function load() {
  const id = ++pending
  failed.value = false
  loading.value = true
  try {
    const res = await getAllArtists({ pageNum: page.value, pageSize: size.value,
      artistName: search.value.trim() || null, gender: type.value, area: country.value || null })
    if (id !== pending) return
    if (res.code !== 0 || !res.data) throw new Error()
    artists.value = res.data.items ?? []
    total.value = res.data.total ?? 0
    results.value?.scrollTo(0, 0)
  } catch {
    if (id === pending) failed.value = true
  } finally {
    if (id === pending) loading.value = false
  }
}
function queue() {
  ++pending
  clearTimeout(timer)
  timer = setTimeout(load, 180)
}
watch([country, type, search, size], () => { page.value = 1; queue() })
watch(page, queue)
onActivated(() => {
  getCountries().then(r => { countries.value = r.data || [] }).catch(() => { failed.value = true })
  load()
})
onDeactivated(() => { clearTimeout(timer); ++pending })
</script>

<template>
  <section class="artists-page">
    <div class="artist-heading">
      <h1>Artists <small>{{ total }}</small></h1>
      <input type="search" placeholder="Search artists" aria-label="Search artists" v-model="search" />
      <select v-model="type" aria-label="Artist type">
        <option v-for="item in artistTypes" :key="item.label" :value="item.value">{{ item.label }}</option>
      </select>
      <label>Country
        <select v-model="country" aria-label="Country">
          <option value="">All countries</option>
          <option v-for="name in countries" :key="name" :value="name">{{ name }}</option>
        </select>
      </label>
      <button class="reset" @click="reset">Reset</button>
    </div>
    <div ref="results" class="artist-results" :aria-busy="loading">
      <p v-if="failed">Could not load artists. <button @click="load">Try again</button></p>
      <div v-else-if="artists.length" class="artist-grid">
        <router-link v-for="artist in artists" :key="artist.artistId" :to="'/artist/' + artist.artistId" class="artist">
          <img v-if="artist.avatar" :src="artist.avatar" alt="" loading="lazy" />
          <span v-else class="initial">{{ artist.artistName[0] }}</span>
          <strong>{{ artist.artistName }}</strong>
          <small>{{ artist.area || artistTypes.find(t => t.value === artist.gender && t.value !== null)?.label || 'Artist' }}</small>
        </router-link>
      </div>
      <p v-else-if="loading">Loading artists…</p>
      <p v-else>No artists match your filters. <button @click="reset">Clear filters</button></p>
    </div>
    <el-pagination v-if="total" v-model:current-page="page" v-model:page-size="size" :total="total"
      :page-sizes="[12,24,36,48]" :pager-count="5" layout="prev, pager, next, sizes" />
  </section>
</template>

<style scoped>
.artists-page {display:flex;flex-direction:column;height:100%;padding:1.6rem 2rem 1rem;gap:1.4rem}
.artist-heading,.artist-heading label {display:flex;align-items:center;gap:.7rem;flex-wrap:wrap}
h1 {font-size:1.8rem;font-weight:700;letter-spacing:-.04em;margin-right:auto}
h1 small {font-size:.875rem;font-weight:500;letter-spacing:0;vertical-align:middle}
.artist-heading label,small,.reset {font-size:.84rem;color:var(--subtle)}
.artist-heading input,select {background:transparent;border:1px solid hsl(var(--border));border-radius:.7rem;padding:.65rem .8rem;font-size:.9rem;color:var(--ink);min-width:0}
.artist-heading input {width:clamp(11rem,19vw,20rem)}
.artist-results {min-height:0;overflow:auto;flex:1}
.artist-grid {display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:2rem 1.5rem;padding:.25rem .5rem 1.4rem}
.artist {display:flex;align-items:center;flex-direction:column;text-align:center;font-size:.97rem;overflow-wrap:anywhere}
.artist img,.initial {width:92%;max-width:204px;aspect-ratio:1;border-radius:50%;object-fit:cover;object-position:50% 32%;margin-bottom:1rem;transition:box-shadow .2s}
.initial {display:grid;place-items:center;background:var(--tint);color:var(--accent);font-size:2rem}
.artist:hover img,.artist:hover .initial {box-shadow:0 0 0 4px var(--highlight)}
.artist small {margin-top:.15rem}
.el-pagination {align-self:center;max-width:100%;flex-wrap:wrap;justify-content:center}
button:hover,.artist-results button {color:var(--primary);text-decoration:underline}
@media(max-width:1350px){.artist-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:970px){.artist-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.artists-page{padding:1rem}}
@media(max-width:620px){.artist-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.artist-heading{gap:.45rem}.artists-page{gap:1rem}.artist-heading input{width:52%}.artist-heading label{font-size:0;gap:0}.artist-heading select{max-width:36vw}.el-pagination :deep(.el-pagination__sizes){display:none}}
</style>
