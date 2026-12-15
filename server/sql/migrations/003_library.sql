-- Apply to the selected Discovify schema before importing a library.
CREATE TABLE IF NOT EXISTS tb_artwork (
    id CHAR(36) PRIMARY KEY,
    kind VARCHAR(20) NOT NULL,
    mime VARCHAR(40) NOT NULL,
    content MEDIUMBLOB NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Private inventory. Only playable, locally managed recordings belong in tb_song.
CREATE TABLE IF NOT EXISTS tb_library_track (
    persistent_id CHAR(16) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
    title VARCHAR(300) NOT NULL,
    artist VARCHAR(300) NOT NULL,
    album VARCHAR(300) NOT NULL,
    duration_ms INT UNSIGNED NOT NULL,
    release_date DATE,
    raw_genre VARCHAR(120),
    genre VARCHAR(255) NOT NULL,
    tag_source VARCHAR(24) NOT NULL,
    song_id BIGINT,
    match_method VARCHAR(32),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_library_song FOREIGN KEY (song_id) REFERENCES tb_song(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tb_recording (
    song_id BIGINT PRIMARY KEY,
    source VARCHAR(32) NOT NULL,
    tag_source VARCHAR(32) NOT NULL,
    source_genres VARCHAR(255),
    tag_scores JSON,
    sha256 CHAR(64) UNIQUE,
    rights_note VARCHAR(512),
    CONSTRAINT fk_recording_song FOREIGN KEY (song_id) REFERENCES tb_song(id) ON DELETE CASCADE
) ENGINE=InnoDB;
ALTER TABLE tb_song MODIFY release_time DATE NULL;
