<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import { deletePlaylist, getAllSongs, savePlaylist } from '@/api/system'
import type { Song } from '@/api/interface'

const emit = defineEmits<{ saved: [id: number]; removed: [] }>()
const visible = ref(false)
const saving = ref(false)
const id = ref<number | null>(null)
const title = ref('')
const description = ref('')
const published = ref(false)
const query = ref('')
const results = ref<Song[]>([])
const tracks = ref<Song[]>([])
const selected = computed(() => new Set(tracks.value.map(s => s.songId)))
let revision = 0
let timer: ReturnType<typeof setTimeout>

function open(existing?: { id: number; name: string; description: string; published: boolean; tracks: Song[] }) {
  id.value = existing?.id ?? null
  title.value = existing?.name ?? ''
  description.value = existing?.description ?? ''
  published.value = existing?.published ?? false
  tracks.value = [...(existing?.tracks || [])]
  query.value = ''
  results.value = []
  visible.value = true
}
onDeactivated(() => { visible.value = false; clearTimeout(timer); ++revision })
defineExpose({ open })
watch(query, term => {
  const current = ++revision
  clearTimeout(timer)
  results.value = []
  if (!term.trim()) return
  timer = setTimeout(async () => {
    try {
      const res = await getAllSongs({ pageNum: 1, pageSize: 30, songName: term.trim() })
      if (current === revision) results.value = res.data?.items || []
    } catch { if (current === revision) ElMessage.error('Search failed. Try again.') }
  }, 220)
})
function toggle(song: Song) {
  if (selected.value.has(song.songId)) tracks.value = tracks.value.filter(s => s.songId !== song.songId)
  else tracks.value.push(song)
}
async function save() {
  if (!title.value.trim() || saving.value) return
  saving.value = true
  try {
    const res = await savePlaylist(id.value, { title: title.value.trim(), introduction: description.value.trim(),
      published: published.value, songIds: tracks.value.map(s => s.songId) })
    if (res.code !== 0) return ElMessage.error(res.message)
    visible.value = false
    emit('saved', res.data)
  } catch { ElMessage.error('Could not save the playlist.') }
  finally { saving.value = false }
}
async function remove() {
  if (!id.value || saving.value) return
  const confirmed = await ElMessageBox.confirm('This will delete the playlist and its comments. Songs stay in the library.',
    'Delete playlist?', { confirmButtonText: 'Delete', cancelButtonText: 'Cancel', type: 'warning' }).catch(() => false)
  if (!confirmed) return
  saving.value = true
  try {
    const res = await deletePlaylist(id.value)
    if (res.code !== 0) return ElMessage.error(res.message)
    visible.value = false
    emit('removed')
  } catch { ElMessage.error('Could not delete the playlist.') }
  finally { saving.value = false }
}
</script>
<template>
  <el-dialog v-model="visible" :title="id ? 'Edit playlist' : 'New playlist'" width="min(520px,94vw)"
    append-to-body destroy-on-close align-center :close-on-click-modal="false">
    <div class="editor">
      <label>Name <el-input v-model="title" placeholder="Playlist name" maxlength="100" /></label>
      <label>Description <el-input v-model="description" placeholder="Optional" maxlength="500" type="textarea" :rows="2" /></label>
      <div class="flex items-center gap-3">
        <el-switch v-model="published" aria-label="Make playlist public" />
        <span>{{ published ? 'Public · Anyone can listen' : 'Private · Only you can listen' }}</span>
      </div>
      <label>Songs ({{ tracks.length }})
        <el-input v-model="query" type="search" clearable placeholder="Find a song by title" />
      </label>
      <div class="track-picker">
        <button v-for="s in query.trim() ? results : tracks" :key="s.songId" @click="toggle(s)">
          <span>{{ s.songName }} · {{ s.artistName }}</span>
          <b>{{ selected.has(s.songId) ? 'Remove' : 'Add' }}</b>
        </button>
        <small v-if="!query.trim() && !tracks.length">Search to add tracks now, or save an empty playlist.</small>
        <small v-if="query.trim() && !results.length">No matching songs.</small>
      </div>
    </div>
    <template #footer>
      <div class="flex items-center gap-2">
        <el-button v-if="id" text type="danger" :disabled="saving" @click="remove">Delete</el-button>
        <div class="flex-1"></div>
        <el-button @click="visible = false" :disabled="saving">Cancel</el-button>
        <el-button type="primary" @click="save" :loading="saving" :disabled="!title.trim()">{{ id ? 'Save' : 'Create' }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.editor {display:grid;gap:1rem;max-height:62vh;overflow:auto;padding:.4rem}
.editor label {display:grid;gap:.25rem;font-weight:600}
.track-picker {max-height:22vh;overflow:auto}
.track-picker button {display:flex;width:100%;justify-content:space-between;gap:.6rem;text-align:left;padding:.5rem;border-bottom:1px solid hsl(var(--border))}
.track-picker b {color:var(--primary)}
</style>
