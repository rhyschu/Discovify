-- Run once after 003. Set @admin_email in this connection for a populated installation.
-- Fail before schema changes on ambiguous owners or an occupied login.
CREATE TEMPORARY TABLE owner_check (ok INT NOT NULL CHECK (ok=1));
INSERT INTO owner_check SELECT
    (SELECT COUNT(*) FROM tb_admin) <= 1 AND
    (NOT EXISTS (SELECT 1 FROM tb_playlist) OR EXISTS (SELECT 1 FROM tb_admin)) AND
    (NOT EXISTS (SELECT 1 FROM tb_admin) OR
        (COALESCE(@admin_email,'') LIKE '%@%.%' AND
         NOT EXISTS (SELECT 1 FROM tb_user WHERE username='admin' OR email=@admin_email)));
DROP TEMPORARY TABLE owner_check;

CREATE TABLE tb_artist_profile (
    artist_id BIGINT PRIMARY KEY,
    wiki_title VARCHAR(255),
    photo_url VARCHAR(500),
    source_url TEXT,
    author TEXT,
    license VARCHAR(100),
    license_url TEXT,
    source_updated DATE,
    checked_at DATE,
    CONSTRAINT fk_profile_artist FOREIGN KEY (artist_id) REFERENCES tb_artist(id) ON DELETE CASCADE
) CHARACTER SET utf8mb4;

ALTER TABLE tb_admin ADD COLUMN user_id BIGINT;
ALTER TABLE tb_playlist ADD COLUMN owner_id BIGINT,
    ADD COLUMN is_public BOOLEAN NOT NULL DEFAULT FALSE,
    ADD INDEX idx_public_playlist(is_public,id),
    ADD INDEX idx_owner_playlist(owner_id,id);

START TRANSACTION;
INSERT INTO tb_user(username,email,password,create_time,update_time,status)
    SELECT 'admin',@admin_email,password,NOW(),NOW(),0 FROM tb_admin;
UPDATE tb_admin SET username='admin', user_id=(SELECT id FROM tb_user WHERE username='admin');
UPDATE tb_playlist SET owner_id=(SELECT user_id FROM tb_admin), is_public=TRUE WHERE owner_id IS NULL;
COMMIT;

ALTER TABLE tb_admin MODIFY user_id BIGINT NOT NULL,
    ADD CONSTRAINT fk_admin_user FOREIGN KEY (user_id) REFERENCES tb_user(id) ON DELETE RESTRICT,
    ADD CONSTRAINT single_admin CHECK (BINARY username = BINARY 'admin'),
    DROP COLUMN password;
ALTER TABLE tb_playlist MODIFY owner_id BIGINT NOT NULL,
    ADD CONSTRAINT fk_playlist_owner FOREIGN KEY (owner_id) REFERENCES tb_user(id) ON DELETE CASCADE;
