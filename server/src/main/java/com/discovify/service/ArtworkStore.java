package com.discovify.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import javax.imageio.ImageIO;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

@Service
public class ArtworkStore {
    private static final Set<String> KINDS = Set.of("users", "artists", "playlists", "banners");
    private final JdbcTemplate db;
    private final String prefix;

    public ArtworkStore(JdbcTemplate db, @Value("${PUBLIC_API_BASE:http://localhost:8080}") String api) {
        this.db = db;
        this.prefix = api.replaceAll("/+$", "") + "/artwork/";
    }

    public record Image(String mime, byte[] data) {}

    public Optional<Image> find(UUID id) {
        return db.query("SELECT mime,content FROM tb_artwork WHERE id=?",
            (rs, row) -> new Image(rs.getString(1), rs.getBytes(2)), id.toString()).stream().findFirst();
    }

    public String store(MultipartFile upload, String kind) throws IOException {
        if (!KINDS.contains(kind) || upload.isEmpty() || upload.getSize() > 5L * 1024 * 1024) {
            throw new IllegalArgumentException("Expected artwork up to 5 MB");
        }
        byte[] bytes = upload.getBytes();
        String mime;
        // Only the local fixture generator creates SVG. Never serve user-provided active markup.
        try (var stream = ImageIO.createImageInputStream(new ByteArrayInputStream(bytes))) {
            var readers = ImageIO.getImageReaders(stream);
            if (!readers.hasNext()) throw new IOException("Unsupported image");
            var reader = readers.next();
            try {
                reader.setInput(stream);
                mime = switch (reader.getFormatName().toLowerCase(java.util.Locale.ROOT)) {
                    case "jpg", "jpeg" -> "image/jpeg";
                    case "png" -> "image/png";
                    case "gif" -> "image/gif";
                    default -> throw new IOException("Expected JPEG, PNG or GIF");
                };
                if ((long) reader.getWidth(0) * reader.getHeight(0) > 25_000_000)
                    throw new IOException("Image dimensions too large");
            } finally {
                reader.dispose();
            }
        }
        String id = UUID.randomUUID().toString();
        db.update("INSERT INTO tb_artwork(id,kind,mime,content) VALUES(?,?,?,?)",id,kind,mime,bytes);
        return prefix + id;
    }

    public void delete(String url) {
        if (url.startsWith(prefix)) {
            String id = UUID.fromString(url.substring(prefix.length())).toString();
            // A single album image may serve several tracks, including tracks from a compilation.
            db.update("""
                DELETE FROM tb_artwork WHERE id=?
                  AND NOT EXISTS (SELECT 1 FROM tb_song WHERE cover_url=?)
                  AND (SELECT COUNT(*) FROM tb_artist WHERE avatar=?) <= 1
                """, id, url, url);
        }
    }
}
