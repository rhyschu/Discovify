package com.discovify.controller;

import com.discovify.constant.JwtClaimsConstant;
import com.discovify.mapper.PlaylistMapper;
import com.discovify.model.entity.Playlist;
import com.discovify.result.Result;
import com.discovify.util.ThreadLocalUtil;
import com.discovify.util.TypeConversionUtil;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/playlist/mine")
public class OwnedPlaylistController {
    private final JdbcTemplate db;
    private final PlaylistMapper playlists;

    public OwnedPlaylistController(JdbcTemplate db, PlaylistMapper playlists) {
        this.db = db;
        this.playlists = playlists;
    }

    public record Edit(@NotBlank @Size(max=100) String title, @Size(max=500) String introduction,
                       @NotNull Boolean published, @Size(max=1000) List<@NotNull @Positive Long> songIds) {}
    public record Summary(long playlistId, String title, String coverUrl, boolean published, int tracks) {}

    private Long caller() {
        Map<String, Object> claims = ThreadLocalUtil.get();
        return TypeConversionUtil.toLong(claims.get(JwtClaimsConstant.USER_ID));
    }

    @GetMapping
    public Result<List<Summary>> mine() {
        return Result.success(db.query("""
            SELECT p.id,p.title,p.cover_url,p.is_public,
            (SELECT COUNT(*) FROM tb_playlist_binding WHERE playlist_id=p.id) AS tracks
            FROM tb_playlist p WHERE p.owner_id=? ORDER BY p.id DESC
            """, (r,i) -> new Summary(r.getLong(1),r.getString(2),r.getString(3),r.getBoolean(4),r.getInt(5)), caller()));
    }

    @Transactional
    @PostMapping
    public Result<Long> create(@Valid @RequestBody Edit input) {
        return save(null, input);
    }

    @Transactional
    @PutMapping("/{id}")
    public Result<Long> update(@PathVariable Long id, @Valid @RequestBody Edit input) {
        return save(id, input);
    }

    private Result<Long> save(Long id, Edit input) {
        Long owner = caller();
        if (id != null && db.queryForList(
                "SELECT id FROM tb_playlist WHERE id=? AND owner_id=? FOR UPDATE", Long.class, id, owner).isEmpty())
            return Result.error("Playlist not found.");
        Playlist list = id == null ? new Playlist().setOwnerId(owner) : playlists.selectById(id);
        list.setTitle(input.title().strip()).setIntroduction(input.introduction() == null ? "" : input.introduction().strip())
                .setPublished(input.published());
        List<Long> songs = input.songIds() == null ? null : input.songIds().stream().distinct().toList();
        if (songs != null && !songs.isEmpty()) {
            var covers = db.queryForList("SELECT cover_url FROM tb_song WHERE id=?", String.class, songs.get(0));
            if (covers.isEmpty()) return Result.error("Song not found.");
            if (list.getCoverUrl() == null || list.getCoverUrl().isBlank()) list.setCoverUrl(covers.get(0));
        }
        if (id == null) playlists.insert(list);
        else playlists.updateById(list);
        Long playlistId = list.getPlaylistId();
        if (songs != null) {
            db.update("DELETE FROM tb_playlist_binding WHERE playlist_id=?", playlistId);
            if (!songs.isEmpty()) db.batchUpdate("INSERT INTO tb_playlist_binding(playlist_id,song_id) VALUES(?,?)",
                    songs, 100, (ps, song) -> {
                        ps.setLong(1, playlistId);
                        ps.setLong(2, song);
                    });
        }
        return Result.success(playlistId);
    }

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        return db.update("DELETE FROM tb_playlist WHERE id=? AND owner_id=?", id, caller()) == 1
                ? Result.success() : Result.error("Playlist not found.");
    }
}
