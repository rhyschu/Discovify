<script setup lang="ts">
import { catalogLabel } from "@/utils/catalogLabels";
import {
  getGenres,
  myPlaylists,
  getAllPlaylists,
  getFavoritePlaylists,
} from '@/api/system'
import coverImg from '@/assets/cover.png'
import { ElNotification } from 'element-plus'
import PlaylistEditor from './PlaylistEditor.vue'
import { UserStore } from '@/stores/modules/user'
const router = useRouter()
const user = UserStore()
const editor = ref<InstanceType<typeof PlaylistEditor>>()
const playlists = ref<{id: number; name: string; coverImgUrl: string; creator: string; private: boolean}[]>([])
let revision = 0

const selected = ref('all')
const searchKeyword = ref('')
const playlistsList = [
  { name: 'Public playlists', value: 'all' },
  { name: 'My playlists', value: 'mine' },
  { name: 'Favorites', value: 'favorite' }
]
const playTags = ref<{ name: string }[]>([])
const selectedTag = ref('All')
const currentPage = ref(1)
const pageSize = ref(12)
const state = reactive({
  size: 'default',
  disabled: false,
  background: false,
  layout: 'total, sizes, prev, pager, next, jumper',
  total: 0,
  pageSizes: [12, 24, 36, 48],
})
const handleSizeChange = () => {
  currentPage.value = 1
  getPlaylists()
}
const handleCurrentChange = () => {
  getPlaylists()
}
const getPlaylists = async () => {
  const request = ++revision
  try {
    const params = {
      pageNum: currentPage.value,
      pageSize: pageSize.value,
      title: searchKeyword.value || null,
      style: selectedTag.value === 'All' ? null : selectedTag.value
    }

    if (selected.value === 'mine') {
      const result = await myPlaylists()
      if (request !== revision) return
      const filtered = result.data.filter(item => item.title.toLowerCase().includes(searchKeyword.value.trim().toLowerCase()))
      state.total = filtered.length
      const start = (currentPage.value - 1) * pageSize.value
      playlists.value = filtered.slice(start, start + pageSize.value).map(item => ({
        id: item.playlistId, name: item.title, coverImgUrl: item.coverUrl || coverImg,
        creator: user.userInfo?.username || 'You', private: !item.published,
      }))
      return
    }
    let res
    if (selected.value === 'favorite') {
      res = await getFavoritePlaylists(params)
    } else {
      res = await getAllPlaylists(params)
    }

    if (request !== revision) return
    if (res.code === 0) {
      playlists.value = (res.data.items ?? []).map(item => ({
        id: item.playlistId,
        name: item.title,
        coverImgUrl: item.coverUrl ?? coverImg,
        creator: item.creator || 'Discovify',
        private: false,
      }))
      state.total = res.data.total ?? 0
    } else {
      ElNotification({
        type: 'error',
        message: 'Could not load playlists',
        duration: 2000,
      })
    }
  } catch (error) {
    ElNotification({
      type: 'error',
      message: 'Could not load playlists',
      duration: 2000,
    })
  }
}
const selectPlaylist = (playlist: string) => {
  if (!user.isLoggedIn && playlist !== 'all') {
    ElNotification({ type: 'info', message: 'Sign in to see your playlists.' })
    return
  }
  playlists.value = []
  selectedTag.value = 'All'
  selected.value = playlist
  currentPage.value = 1
  getPlaylists()
}
const handleSearch = () => {
  currentPage.value = 1 
  getPlaylists()
}
const handleKeyPress = (e: KeyboardEvent) => {
  if (e.key === 'Enter') {
    handleSearch()
  }
}

onMounted(() => {
  playTags.value = [{name: 'All'}]
  getGenres().then(res => {
    if (res.code === 0) playTags.value.push(...res.data.filter(g => g.playlists > 0))
  }).catch(() => { /* All playlists remain available */ })
})
onActivated(getPlaylists)
watch(() => user.isLoggedIn, () => { selectPlaylist('all') })
</script>
<template>
  <div class="flex flex-col h-full flex-1 overflow-hidden bg-background px-4 py-2">
    <div class="py-4">
      <div class="flex flex-col sm:flex-row gap-4">
        <div class="relative flex-grow">
          <icon-mdi:magnify
            class="lucide lucide-search absolute left-2 top-1/2 transform -translate-y-1/2 text-muted-foreground" />
          <input v-model="searchKeyword" @keydown="handleKeyPress"
            class="flex h-10 max-w-full rounded-lg border border-input transform duration-300 bg-background px-3 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-0 pl-10 w-72"
            placeholder="Search playlists..." type="search" />
        </div>
        <button v-if="user.isLoggedIn" class="secondary-button" @click="editor?.open()">+ New playlist</button>
        <el-select v-if="selected !== 'mine'" style="max-width:12rem" class="w-48" v-model="selectedTag" @change="handleSearch">
          <el-option v-for="item in playTags" :key="item.name" :label="catalogLabel(item.name)" :value="item.name" />
        </el-select>
      </div>
    </div>
    <div class="flex-grow flex flex-col overflow-x-hidden cursor-pointer">
      <div class="border-b pb-1">
        <div
          class="inline-flex h-10 items-center rounded-lg bg-muted/70 p-1 text-muted-foreground w-full justify-start mb-2 overflow-x-auto">
          <button v-for="playlist in playlistsList" :key="playlist.value" @click="selectPlaylist(playlist.value)"
            :class="{
              'bg-activeMenuBg text-foreground shadow-sm':
                selected === playlist.value,
            }"
            class="inline-flex items-center justify-center whitespace-nowrap rounded-sm px-3 py-1.5 text-sm font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50">
            {{ playlist.name }}
          </button>
        </div>
      </div>
      <div class="flex-1 overflow-x-hidden my-2">
        <p v-if="!playlists.length" class="py-6 text-center text-muted-foreground">No playlists here yet.</p>
        <div class="grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] gap-6">
          <div v-for="playlist in playlists" :key="playlist.id" @click="router.push('/playlist/' + playlist.id)"
            class="rounded-lg hover:bg-background transition duration-300 border bg-card text-card-foreground shadow-sm overflow-hidden hover:shadow-lg">
            <div class="flex flex-col space-y-1.5 p-0">
              <div class="relative">
                <el-image lazy :alt="playlist.name" class="w-full aspect-square object-cover"
                  :src="playlist.coverImgUrl" />
                <button
                  class="inline-flex items-center justify-center gap-2 whitespace-nowrap text-sm font-medium ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0 bg-secondary text-secondary-foreground hover:bg-secondary/80 h-10 w-10 absolute bottom-2 right-2 rounded-full">
                  <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none"
                    stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
                    class="lucide lucide-play h-4 w-4">
                    <polygon points="6 3 20 12 6 21 6 3"></polygon>
                  </svg>
                </button>
              </div>
            </div>
            <div class="px-4 pb-2">
              <h3 class="font-semibold tracking-tight text-base mb-2 line-clamp-1">
                {{ playlist.name }}
              </h3>
              <div class="flex items-center text-sm text-muted-foreground">
                <span>{{ playlist.creator }}{{ playlist.private ? ' · Private' : '' }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
    <PlaylistEditor ref="editor" @saved="id => router.push('/playlist/' + id)" />
    <nav class="mx-auto flex w-full justify-center mt-3">
      <el-pagination v-model:page-size="pageSize" v-model:currentPage="currentPage" v-bind="state"
        @size-change="handleSizeChange" @current-change="handleCurrentChange" class="mb-3" />
    </nav>
  </div>
</template>
