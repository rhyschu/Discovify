package com.discovify.controller;

import com.discovify.result.Result;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import java.util.List;

@RestController
public class CatalogController {
    private final JdbcTemplate db;
    public CatalogController(JdbcTemplate db) { this.db = db; }

    public record Genre(String name, int songs, int playlists) {}

    @GetMapping("/catalog/countries")
    public Result<List<String>> countries() {
        return Result.success(db.queryForList(
            "SELECT DISTINCT area FROM tb_artist WHERE area IS NOT NULL AND area<>'' ORDER BY area", String.class));
    }

    @GetMapping("/catalog/genres")
    public Result<List<Genre>> genres() {
        return Result.success(db.query("""
            SELECT st.name, COALESCE(s.n,0), COALESCE(p.n,0)
            FROM tb_style st
            LEFT JOIN (SELECT style_id,COUNT(*) n FROM tb_genre GROUP BY style_id) s ON st.id=s.style_id
            LEFT JOIN (SELECT style,COUNT(*) n FROM tb_playlist WHERE is_public=1 GROUP BY style) p ON st.name=p.style
            ORDER BY st.name
            """, (rs,n) -> new Genre(rs.getString(1),rs.getInt(2),rs.getInt(3))));
    }
}
