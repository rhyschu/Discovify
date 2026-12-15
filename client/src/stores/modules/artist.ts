import { defineStore } from 'pinia'
import type { Song } from '@/api/interface'

interface ArtistInfo {
  sourceUrl?: string
  author?: string
  license?: string
  licenseUrl?: string
  artistId: number
  artistName: string
  avatar: string
  birth: string
  area: string
  introduction: string
  songs: Song[]
}

export const useArtistStore = defineStore('ArtistStore', {
  state: () => ({
    artistInfo: null as ArtistInfo | null,
  }),
  actions: {
    setArtistInfo(info: ArtistInfo | null) {
      this.artistInfo = info
    },
  },
}) 