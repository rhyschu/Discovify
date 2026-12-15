package com.discovify;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.redis.core.StringRedisTemplate;
import java.time.Duration;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

@SpringBootTest
public class RedisConnectionTest {

    @Autowired
    private StringRedisTemplate stringRedisTemplate;

    @Test
    public void testRedisConnection() {
        String key = "discovify:test:" + UUID.randomUUID();
        try {
            stringRedisTemplate.opsForValue().set(key, "testValue", Duration.ofMinutes(1));
            assertEquals("testValue", stringRedisTemplate.opsForValue().get(key));
        } finally {
            stringRedisTemplate.delete(key);
        }
        assertNull(stringRedisTemplate.opsForValue().get(key), "Test key deleted");
    }

}
