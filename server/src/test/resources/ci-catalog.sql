-- Synthetic records for the disposable CI database only.
INSERT INTO tb_user (id,username,password,email,create_time,update_time,status)
VALUES (1,'admin','disabled','owner@example.test',NOW(),NOW(),0),
       (2,'listener','disabled','listener@example.test',NOW(),NOW(),0);
INSERT INTO tb_admin (username,user_id) VALUES ('admin',1);
INSERT INTO tb_artist (name,area) VALUES ('Test A','Canada'),('Test B','Japan'),('Test C','Italy');
INSERT INTO tb_artist_profile (artist_id,checked_at) SELECT id,CURRENT_DATE FROM tb_artist;
INSERT INTO tb_song (artist_id,name,album,duration,style,audio_url,release_time)
WITH RECURSIVE numbers(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM numbers WHERE n<45)
SELECT 1+MOD(n,3),CONCAT('Track ',n),CONCAT('Volume ',MOD(n,5)),'180','Rock',
       '/tone.wav','2025-01-01' FROM numbers;
INSERT INTO tb_style(name) VALUES ('Rock');
INSERT INTO tb_genre(song_id,style_id) SELECT s.id,st.id FROM tb_song s JOIN tb_style st ON st.name='Rock';
