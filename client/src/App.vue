<script setup lang="ts">
import DefaultLayout from '@/layout/index.vue'
import { applyAppearance } from '@/stores/modules/theme'
applyAppearance()
</script>

<template>
  <DefaultLayout />
</template>
