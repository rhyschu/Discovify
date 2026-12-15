package com.discovify.controller;

import com.discovify.service.ArtworkStore;
import java.time.Duration;
import java.util.UUID;
import org.springframework.http.CacheControl;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
public class ArtworkController {
    private final ArtworkStore store;

    public ArtworkController(ArtworkStore store) {
        this.store = store;
    }

    @GetMapping("/artwork/{id}")
    public ResponseEntity<byte[]> image(@PathVariable UUID id) {
        return store.find(id).map(image -> ResponseEntity.ok()
            .header("X-Content-Type-Options", "nosniff")
            .header("Content-Security-Policy","default-src 'none'; sandbox")
            .cacheControl(CacheControl.maxAge(Duration.ofHours(24)).cachePublic())
            .contentType(MediaType.parseMediaType(image.mime())).body(image.data()))
            .orElseGet(() -> ResponseEntity.notFound().build());
    }
}
