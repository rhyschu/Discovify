package com.discovify.service.impl;

import com.discovify.constant.MessageConstant;
import com.discovify.service.MinioService;
import com.discovify.service.ArtworkStore;
import io.minio.MinioClient;
import io.minio.PutObjectArgs;
import io.minio.RemoveObjectArgs;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.InputStream;
import java.util.UUID;

@Service
public class MinioServiceImpl implements MinioService {

    private final MinioClient minioClient;

    @Value("${minio.bucket}")
    private String bucketName;

    @Value("${minio.endpoint}")
    private String endpoint;

    private final ArtworkStore artwork;

    public MinioServiceImpl(MinioClient minioClient, ArtworkStore artwork) {
        this.artwork = artwork;
        this.minioClient = minioClient;
    }

    @Override
    public String uploadFile(MultipartFile file, String folder) {
        try {
            if (!"songs".equals(folder) && !"songCovers".equals(folder)) return artwork.store(file, folder);
            String fileName = folder + "/" + UUID.randomUUID() + "-" +
                    java.util.Objects.toString(file.getOriginalFilename(), "upload").replaceAll("[^a-zA-Z0-9._-]", "_");
            InputStream inputStream = file.getInputStream();
            minioClient.putObject(
                    PutObjectArgs.builder()
                            .bucket(bucketName)
                            .object(fileName)
                            .stream(inputStream, file.getSize(), -1)
                            .contentType(file.getContentType())
                            .build()
            );
            return endpoint + "/" + bucketName + "/" + fileName;

        } catch (Exception e) {
            throw new RuntimeException(MessageConstant.FILE_UPLOAD + MessageConstant.FAILED + ": " + e.getMessage());
        }
    }

    @Override
    public void deleteFile(String fileUrl) {
        try {
            String base = endpoint + "/" + bucketName + "/";
            if (!fileUrl.startsWith(base)) {
                artwork.delete(fileUrl);
                return;
            }
            String filePath = fileUrl.substring(base.length());
            if (!filePath.startsWith("songs/") && !filePath.startsWith("songCovers/")) return;
            minioClient.removeObject(
                    RemoveObjectArgs.builder()
                            .bucket(bucketName)
                            .object(filePath)
                            .build()
            );

        } catch (Exception e) {
            throw new RuntimeException("Could not delete file: " + e.getMessage());
        }
    }
}
