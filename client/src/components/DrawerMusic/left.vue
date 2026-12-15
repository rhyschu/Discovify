<script setup lang="ts">
import { formatTime } from '@/utils'
import { Icon } from '@iconify/vue'
import type { SongDetail } from '@/api/interface'
import { ref, inject, type Ref } from 'vue'
import { useAudioPlayer } from '@/hooks/useAudioPlayer'
import vinylImg from '@/assets/vinyl.png'
import Recently from '../../layout/components/footer/components/recently.vue'

const {
  currentTrack,
  isPlaying,
  currentTime,
  duration,
  nextTrack,
  prevTrack,
  togglePlayPause,
  seek,
  setPlayMode,
} = useAudioPlayer()

const songDetail = inject<Ref<SongDetail | null>>('songDetail')
const playModes = {
  order: {
    icon: 'ri:order-play-line',
    next: 'shuffle',
    tooltip: 'Play in order'
  },
  shuffle: {
    icon: 'ri:shuffle-line',
    next: 'loop',
    tooltip: 'Shuffle'
  },
  loop: {
    icon: 'ri:repeat-2-line',
    next: 'single',
    tooltip: 'Repeat all'
  },
  single: {
    icon: 'ri:repeat-one-line',
    next: 'order',
    tooltip: 'Repeat one'
  }
}

const currentMode = ref('order')

const togglePlayMode = () => {
  const nextMode = playModes[currentMode.value].next
  currentMode.value = nextMode
  setPlayMode(nextMode)
}
</script>

<template>
  <div class="track-panel w-full h-[calc(80vh-8rem)] relative inset-0 px-4 flex flex-col items-center">
    <div class="flex flex-1 flex-col gap-4 items-center justify-center w-full">
      
      <div :class="` ${isPlaying ? 'is-playing' : ''}`">
        <div class="album">
          <div class="album-art rounded-md" :style="{
            backgroundImage: `url(${songDetail?.coverUrl || currentTrack.cover})`
          }"></div>
          <div class="vinyl" :style="{
            animationPlayState: isPlaying ? 'running' : 'paused',
            backgroundImage: `url(${vinylImg}), url(${songDetail?.coverUrl || currentTrack.cover})`
          }"></div>
        </div>
      </div>
      
      <div class="track-heading flex flex-col items-center gap-2 mt-10">
        <h2 class="text-3xl font-bold text-primary-foreground">
          {{ songDetail?.songName || currentTrack.title }}
        </h2>
        <p class="text-xl text-inactive">{{ songDetail?.artistName || currentTrack.artist }}</p>
      </div>
      
      <div class="seek-panel flex gap-2 w-full items-center justify-center mt-8">
        <div class="flex items-center gap-2 w-2/4">
          <span class="text-xs w-10 text-foreground/50 text-center">{{
            formatTime(currentTime)
          }}</span>
          <el-slider v-model="currentTime" :show-tooltip="false" @change="seek" :max="duration" class="flex-1"
            size="small" />
          <span class="text-xs w-10 text-foreground/50 text-center">{{
            formatTime(duration)
          }}</span>
        </div>
      </div>
      <div class="player-controls flex items-center justify-center gap-14 w-2/4 mt-12">
        <el-tooltip :content="playModes[currentMode].tooltip" placement="top" effect="dark">
          <el-button text circle @click="togglePlayMode">
            <Icon :icon="playModes[currentMode].icon" class="text-2xl" />
          </el-button>
        </el-tooltip>
        <el-button text circle class="!p-3" @click="prevTrack">
          <icon-solar:skip-previous-bold class="text-2xl" />
        </el-button>
        <el-button text circle class="!p-3" @click="togglePlayPause">
          <Icon
            :icon="isPlaying ? 'ic:round-pause-circle' : 'material-symbols:play-circle'"
            class="text-7xl"
            :color="'#2a68fa'"
          />
        </el-button>
        <el-button text circle class="!p-3" @click="nextTrack">
          <icon-solar:skip-previous-bold class="scale-x-[-1] text-2xl" />
        </el-button>
        <el-button text circle class="scale-125 text-primary-foreground">
          <Recently />
        </el-button>
      </div>
    </div>
  </div>
</template>

<style scoped lang="scss">
.album {
  box-shadow: 3px 3px 15px rgba(0, 0, 0, 0.65);
  height: 100%;
  position: relative;
  width: 100%;
  z-index: 10;
  border-radius: 8px;
}

.album-art {
  background-position: center;
  background-size: cover;
  background-repeat: no-repeat;
  height: 315px;
  position: relative;
  width: 325px;
  z-index: 10;
}

.vinyl {
  animation: spin 2s linear infinite;
  transition: all 500ms;
  background-position: center, center;
  background-size: cover, 40% auto;
  background-repeat: no-repeat;
  border-radius: 100%;
  box-shadow: 0 0 10px rgba(0, 0, 0, 0.8);
  height: 300px;
  left: 5%;
  position: absolute;
  top: 8px;
  width: 300px;
  z-index: 5;
  will-change: transform, left;

  .is-playing & {
    left: 52%;
  }
}

@media (max-width: 1040px) {
  .track-panel { height: auto; padding: 0; }
  .album-art { width: min(54vw, 260px); height: auto; aspect-ratio: 1; }
  .vinyl { width: 94%; height: 94%; top: 3%; }
  .is-playing .vinyl { left: 31%; }
  .track-heading { margin-top: .35rem; text-align: center; overflow-wrap: anywhere; }
  .track-heading h2 { font-size: 1.4rem; line-height: 1.25; }
  .track-heading p { font-size: 1rem; }
  .seek-panel { margin-top: 0; }
  .seek-panel > div { width: min(96%, 420px); }
  .player-controls { width: min(100%, 360px); justify-content: space-between; gap: 0; margin: .6rem 0; }
  .player-controls .el-button { margin: 0; }
  .player-controls .el-button:nth-child(3) { flex: 0 0 62px; }
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }

  to {
    transform: rotate(360deg);
  }
}
</style>
