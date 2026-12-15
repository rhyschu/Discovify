package com.discovify.service;

import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionalEventListener;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** Database-backed catch-up handles imports made while the API was offline. */
@Component
public class ArtistPhotoRefresh {
    public record CatalogChanged() {}

    private static final Logger log = LoggerFactory.getLogger(ArtistPhotoRefresh.class);
    private final JdbcTemplate db;
    private final Path root;
    private final String python;
    private final AtomicBoolean queued = new AtomicBoolean();
    private final java.util.concurrent.ScheduledExecutorService worker =
            Executors.newSingleThreadScheduledExecutor(r -> {
                Thread thread = new Thread(r, "artist-photos");
                thread.setDaemon(true);
                return thread;
            });

    public ArtistPhotoRefresh(JdbcTemplate db, @Value("${artist.root:..}") String root,
                              @Value("${artist.python:}") String python) {
        this.db = db;
        this.root = Path.of(root).toAbsolutePath().normalize();
        String executable = System.getProperty("os.name").startsWith("Windows")
                ? ".venv/Scripts/python.exe" : ".venv/bin/python";
        this.python = python.isBlank() ? this.root.resolve(executable).toString() : python;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void start() {
        worker.scheduleWithFixedDelay(this::schedule, 0, 1, TimeUnit.MINUTES);
    }

    @TransactionalEventListener(fallbackExecution = true)
    public void changed(CatalogChanged event) {
        schedule();
    }

    private void schedule() {
        if (queued.compareAndSet(false, true)) worker.execute(() -> {
            queued.set(false);
            scan();
        });
    }

    private void scan() {
        Process child = null;
        try {
            Boolean due = db.queryForObject("""
                SELECT EXISTS(SELECT 1 FROM tb_artist a
                    LEFT JOIN tb_artist_profile p ON a.id=p.artist_id
                    WHERE EXISTS (SELECT 1 FROM tb_song s WHERE s.artist_id=a.id)
                    AND (p.checked_at IS NULL OR p.checked_at < CURRENT_DATE - INTERVAL 3 YEAR
                      OR (p.source_updated < CURRENT_DATE - INTERVAL 3 YEAR
                          AND p.checked_at <= p.source_updated + INTERVAL 3 YEAR)))
                """, Boolean.class);
            if (!Boolean.TRUE.equals(due)) return;
            if (!Files.isRegularFile(root.resolve("tools/artist_photos.py"))) {
                log.warn("Photo worker unavailable. Check artist.root: {}", root);
                return;
            }
            child = new ProcessBuilder(python, "-B", "tools/artist_photos.py")
                    .directory(root.toFile()).inheritIO().start();
            if (!child.waitFor(30, TimeUnit.MINUTES) || child.exitValue() != 0)
                log.warn("Artist refresh incomplete. Unprocessed artists remain eligible.");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Exception e) {
            log.warn("Could not refresh artist photos: {}", e.getMessage());
        } finally {
            if (child != null && child.isAlive()) child.destroy();
        }
    }

    @PreDestroy
    public void stop() {
        worker.shutdownNow();
    }
}
