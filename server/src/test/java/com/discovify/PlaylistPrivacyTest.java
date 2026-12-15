package com.discovify;

import com.discovify.util.JwtUtil;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
@Transactional
class PlaylistPrivacyTest {
    @Autowired MockMvc http;
    @Autowired StringRedisTemplate redis;
    @Autowired JdbcTemplate db;
    @Autowired ObjectMapper json;

    private String login(long id) {
        String token = JwtUtil.generateToken(Map.of("role","ROLE_USER","userId",id,"testNonce",UUID.randomUUID().toString()));
        redis.opsForValue().set(token,token, Duration.ofMinutes(1));
        return token;
    }

    @Test
    void privateListsStayPrivateAfterPublicationAndRevocation() throws Exception {
        var users = db.queryForList("SELECT id FROM tb_user WHERE status=0 ORDER BY id LIMIT 2", Long.class);
        var song = db.queryForObject("SELECT MIN(id) FROM tb_song", Long.class);
        String owner = login(users.get(0)), visitor = login(users.get(1));
        String title = UUID.randomUUID().toString();
        String draft = json.writeValueAsString(Map.of("title", title, "published", false,
                "songIds", List.of(song, song), "ownerId", users.get(1)));
        try {
            var response = http.perform(post("/playlist/mine").header("Authorization",owner)
                    .contentType(MediaType.APPLICATION_JSON).content(draft))
                    .andExpect(jsonPath("$.code").value(0)).andReturn().getResponse();
            long id = json.readTree(response.getContentAsByteArray()).get("data").asLong();
            String detail = "/playlist/getPlaylistDetail/" + id;
            String edit = "/playlist/mine/" + id;
            String filter = json.writeValueAsString(Map.of("pageNum",1,"pageSize",10,"title",title));
            http.perform(get(detail).header("Authorization",owner))
                    .andExpect(jsonPath("$.data.songs.length()").value(1))
                    .andExpect(jsonPath("$.data.editable").value(true));
            http.perform(get(detail)).andExpect(jsonPath("$.code").value(1));
            http.perform(get(detail).header("Authorization",visitor)).andExpect(jsonPath("$.code").value(1));
            http.perform(put(edit).header("Authorization",visitor).contentType(MediaType.APPLICATION_JSON).content(draft))
                    .andExpect(jsonPath("$.code").value(1));
            http.perform(delete(edit).header("Authorization",visitor)).andExpect(jsonPath("$.code").value(1));
            http.perform(post("/playlist/getAllPlaylists").contentType(MediaType.APPLICATION_JSON).content(filter))
                    .andExpect(jsonPath("$.data.total").value(0));
            http.perform(put(edit).header("Authorization",owner).contentType(MediaType.APPLICATION_JSON)
                    .content(draft.replace("false", "true"))).andExpect(jsonPath("$.code").value(0));
            http.perform(get(detail)).andExpect(jsonPath("$.data.editable").value(false));
            http.perform(post("/favorite/collectPlaylist").param("playlistId",Long.toString(id))
                    .header("Authorization",visitor)).andExpect(jsonPath("$.code").value(0));
            http.perform(put(edit).header("Authorization",owner).contentType(MediaType.APPLICATION_JSON)
                    .content(draft)).andExpect(jsonPath("$.code").value(0));
            http.perform(post("/favorite/getFavoritePlaylists").header("Authorization",visitor)
                    .contentType(MediaType.APPLICATION_JSON).content(filter)).andExpect(jsonPath("$.data.total").value(0));
            redis.delete(owner);
            http.perform(get(detail).header("Authorization",owner)).andExpect(status().isUnauthorized());
        } finally {
            redis.delete(List.of(owner,visitor));
        }
    }

    @Test
    void oneAdministratorAndNoPublicRegistration() throws Exception {
        assertEquals(1, db.queryForObject("SELECT COUNT(*) FROM tb_admin a JOIN tb_user u ON u.id=a.user_id WHERE u.username='admin'", Integer.class));
        http.perform(post("/admin/register")).andExpect(status().is4xxClientError());
    }
}
