import { http } from "@/utils/http";
import { onMounted, ref } from "vue";

export type Genre = { name: string; songs: number; playlists: number };
export function getGenres() {
  return http.request<{ code: number; data: Genre[] }>("get", "/catalog/genres");
}
export function useGenres() {
  const names = ref<string[]>([]);
  onMounted(async () => {
    const result = await getGenres();
    if (result.code === 0) names.value = result.data.map(item => item.name);
  });
  return names;
}
