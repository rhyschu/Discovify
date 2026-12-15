import { getAllUsersCount, getAllArtistsCount, getAllSongsCount, getAllPlaylistsCount } from "@/api/data";
import { getGenres, type Genre } from "@/api/genres";
import { onMounted, ref } from "vue";
import { message } from "@/utils/message";

export default () => {
  const userCount = ref(0), artistCount = ref(0), songCount = ref(0), playlistCount = ref(0);
  const genres = ref<Genre[]>([]);
  const areas = ["美国", "中国", "韩国", "日本", "德国", "英国"];
  const areaCounts = ref<number[]>([]);
  const genderCounts = ref<{name: string; value: number}[]>([]);
  onMounted(async () => {
    try {
      const [catalog, ...responses] = await Promise.all([
        getGenres(), getAllUsersCount(), getAllArtistsCount(), getAllSongsCount(), getAllPlaylistsCount(),
        ...areas.map(a => getAllArtistsCount(undefined, a)), getAllArtistsCount(0), getAllArtistsCount(1)
      ]);
      if (catalog.code !== 0 || responses.some(r => r.code !== 0)) throw Error();
      genres.value = catalog.data.filter(g => g.songs).sort((a,b) => b.songs-a.songs);
      const counts = responses.map(r => Number(r.data));
      [userCount.value, artistCount.value, songCount.value, playlistCount.value] = counts;
      areaCounts.value = counts.slice(4,10);
      genderCounts.value = ["Male","Female"].map((name,i) => ({ name, value: counts[i+10] }));
    } catch {
      message("Could not load the catalog summary.", { type: "error" });
    }
  });
  return {userCount, artistCount, songCount, playlistCount, genres, areaCounts, genderCounts};
};
