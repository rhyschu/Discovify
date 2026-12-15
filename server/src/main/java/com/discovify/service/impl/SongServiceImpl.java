package com.discovify.service.impl;

import com.discovify.constant.JwtClaimsConstant;
import com.discovify.constant.MessageConstant;
import com.discovify.enumeration.LikeStatusEnum;
import com.discovify.enumeration.RoleEnum;
import com.discovify.mapper.GenreMapper;
import com.discovify.mapper.SongMapper;
import com.discovify.mapper.StyleMapper;
import com.discovify.mapper.UserFavoriteMapper;
import com.discovify.model.dto.SongAddDTO;
import com.discovify.model.dto.SongAndArtistDTO;
import com.discovify.model.dto.SongDTO;
import com.discovify.model.dto.SongUpdateDTO;
import com.discovify.model.entity.Genre;
import com.discovify.model.entity.Song;
import com.discovify.model.entity.Style;
import com.discovify.model.entity.UserFavorite;
import com.discovify.model.vo.SongAdminVO;
import com.discovify.model.vo.SongDetailVO;
import com.discovify.model.vo.SongVO;
import com.discovify.result.PageResult;
import com.discovify.result.Result;
import com.discovify.service.ISongService;
import com.discovify.service.MinioService;
import com.discovify.util.JwtUtil;
import com.discovify.util.TypeConversionUtil;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.core.metadata.IPage;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.BeanUtils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.cache.annotation.CacheConfig;
import org.springframework.cache.annotation.CacheEvict;
import org.springframework.cache.annotation.Cacheable;
import org.springframework.stereotype.Service;
import org.springframework.context.ApplicationEventPublisher;
import com.discovify.service.ArtistPhotoRefresh;
import org.springframework.transaction.annotation.Transactional;

import java.util.*;
import java.util.function.Function;
import java.util.stream.Collectors;

@Service
@CacheConfig(cacheNames = "songCache")
public class SongServiceImpl extends ServiceImpl<SongMapper, Song> implements ISongService {

    @Autowired
    private SongMapper songMapper;
    @Autowired
    private ApplicationEventPublisher events;
    @Autowired
    private UserFavoriteMapper userFavoriteMapper;
    @Autowired
    private StyleMapper styleMapper;
    @Autowired
    private GenreMapper genreMapper;
    @Autowired
    private MinioService minioService;

    @Override
    public Result<PageResult<SongVO>> getAllSongs(SongDTO songDTO, HttpServletRequest request) {
        String token = request.getHeader("Authorization");
        if (token != null && token.startsWith("Bearer ")) {
            token = token.substring(7);
        }

        Map<String, Object> map = null;
        if (token != null && !token.isEmpty()) {
            map = JwtUtil.parseToken(token);
        }
        Page<SongVO> page = new Page<>(songDTO.getPageNum(), songDTO.getPageSize());
        // The sort references joined artist columns; retain the complete query for counting.
        page.setOptimizeCountSql(false);
        IPage<SongVO> songPage = songMapper.getSongsWithArtist(page, songDTO.getSongName(), songDTO.getArtistName(), songDTO.getAlbum(), songDTO.getSortBy(), songDTO.getSortOrder());
        if (songPage.getRecords().isEmpty()) {
            return Result.success(MessageConstant.DATA_NOT_FOUND, new PageResult<>(0L, null));
        }
        List<SongVO> songVOList = songPage.getRecords().stream()
                .peek(songVO -> songVO.setLikeStatus(LikeStatusEnum.DEFAULT.getId()))
                .toList();
        if (map != null) {
            String role = (String) map.get(JwtClaimsConstant.ROLE);
            if (role.equals(RoleEnum.USER.getRole())) {
                Object userIdObj = map.get(JwtClaimsConstant.USER_ID);
                Long userId = TypeConversionUtil.toLong(userIdObj);
                List<UserFavorite> favoriteSongs = userFavoriteMapper.selectList(new QueryWrapper<UserFavorite>()
                        .eq("user_id", userId)
                        .eq("type", 0));
                Set<Long> favoriteSongIds = favoriteSongs.stream()
                        .map(UserFavorite::getSongId)
                        .collect(Collectors.toSet());
                for (SongVO songVO : songVOList) {
                    if (favoriteSongIds.contains(songVO.getSongId())) {
                        songVO.setLikeStatus(LikeStatusEnum.LIKE.getId());
                    }
                }
            }
        }

        return Result.success(new PageResult<>(songPage.getTotal(), songVOList));
    }

    @Override
    @Cacheable(key = "#songDTO.pageNum + '-' + #songDTO.pageSize + '-' + #songDTO.songName + '-' + #songDTO.album + '-' + #songDTO.artistId + '-' + #songDTO.sortBy + '-' + #songDTO.sortOrder")
    public Result<PageResult<SongAdminVO>> getAllSongsByArtist(SongAndArtistDTO songDTO) {
        Page<SongAdminVO> page = new Page<>(songDTO.getPageNum(), songDTO.getPageSize());
        page.setOptimizeCountSql(false);
        IPage<SongAdminVO> songPage = songMapper.getSongsWithArtistName(page, songDTO.getArtistId(), songDTO.getSongName(), songDTO.getAlbum(), songDTO.getSortBy(), songDTO.getSortOrder());

        if (songPage.getRecords().isEmpty()) {
            return Result.success(MessageConstant.DATA_NOT_FOUND, new PageResult<>(0L, null));
        }

        return Result.success(new PageResult<>(songPage.getTotal(), songPage.getRecords()));
    }

    @Override
    // Only guests share a detail response. Authenticated responses carry a personal like status.
    @Cacheable(key = "'detail:v2:' + #songId", condition = "#request.getHeader('Authorization') == null")
    public Result<SongDetailVO> getSongDetail(Long songId, HttpServletRequest request) {
        SongDetailVO songDetailVO = songMapper.getSongDetailById(songId);
        String token = request.getHeader("Authorization");
        if (token != null && token.startsWith("Bearer ")) {
            token = token.substring(7);
        }

        Map<String, Object> map = null;
        if (token != null && !token.isEmpty()) {
            map = JwtUtil.parseToken(token);
        }
        if (map != null) {
            String role = (String) map.get(JwtClaimsConstant.ROLE);
            if (role.equals(RoleEnum.USER.getRole())) {
                Object userIdObj = map.get(JwtClaimsConstant.USER_ID);
                Long userId = TypeConversionUtil.toLong(userIdObj);
                UserFavorite favoriteSong = userFavoriteMapper.selectOne(new QueryWrapper<UserFavorite>()
                        .eq("user_id", userId)
                        .eq("type", 0)
                        .eq("song_id", songId));
                if (favoriteSong != null) {
                    songDetailVO.setLikeStatus(LikeStatusEnum.LIKE.getId());
                }
            }
        }

        return Result.success(songDetailVO);
    }

    @Override
    public Result<Long> getAllSongsCount(String style) {
        QueryWrapper<Song> queryWrapper = new QueryWrapper<>();
        if (style != null) {
            queryWrapper.apply("FIND_IN_SET({0}, style) > 0", style);
        }

        return Result.success(songMapper.selectCount(queryWrapper));
    }

    private List<Style> resolveGenres(String input) {
        List<String> names = Arrays.stream(input.split(",")).map(String::trim)
                .filter(g -> !g.isEmpty()).distinct().toList();
        if (names.isEmpty()) return List.of();
        var byName = styleMapper.selectList(new QueryWrapper<Style>().in("name", names))
                .stream().collect(Collectors.toMap(Style::getName, Function.identity()));
        if (!byName.keySet().containsAll(names)) return List.of();
        return names.stream().map(byName::get).toList();
    }

    private void linkGenres(Long songId, List<Style> styles) {
        for (Style style : styles) {
            Genre genre = new Genre();
            genre.setSongId(songId);
            genre.setStyleId(style.getStyleId());
            genreMapper.insert(genre);
        }
    }

    @Override
    @Transactional
    @CacheEvict(cacheNames = "songCache", allEntries = true)
    public Result addSong(SongAddDTO dto) {
        var styles = resolveGenres(Objects.toString(dto.getStyle(), ""));
        if (styles.isEmpty()) return Result.error("Select one or more catalog genres.");
        Song song = new Song();
        BeanUtils.copyProperties(dto, song);
        song.setStyle(styles.stream().map(Style::getName).collect(Collectors.joining(",")));
        if (songMapper.insert(song) == 0) return Result.error(MessageConstant.ADD + MessageConstant.FAILED);
        linkGenres(song.getSongId(), styles);
        events.publishEvent(new ArtistPhotoRefresh.CatalogChanged());
        return Result.success(MessageConstant.ADD + MessageConstant.SUCCESS);
    }

    @Override
    @Transactional
    @CacheEvict(cacheNames = "songCache", allEntries = true)
    public Result updateSong(SongUpdateDTO dto) {
        if (songMapper.selectById(dto.getSongId()) == null) {
            return Result.error(MessageConstant.SONG + MessageConstant.NOT_FOUND);
        }
        Song song = new Song();
        BeanUtils.copyProperties(dto, song);
        var styles = resolveGenres(Objects.toString(dto.getStyle(), ""));
        if (dto.getStyle() != null) {
            if (styles.isEmpty()) return Result.error("Select one or more catalog genres.");
            song.setStyle(styles.stream().map(Style::getName).collect(Collectors.joining(",")));
        }
        if (songMapper.updateById(song) == 0) return Result.error(MessageConstant.UPDATE + MessageConstant.FAILED);
        events.publishEvent(new ArtistPhotoRefresh.CatalogChanged());
        if (dto.getStyle() != null) {
            genreMapper.delete(new QueryWrapper<Genre>().eq("song_id", dto.getSongId()));
            linkGenres(dto.getSongId(), styles);
        }
        return Result.success(MessageConstant.UPDATE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "songCache", allEntries = true)
    public Result updateSongCover(Long songId, String coverUrl) {
        Song song = songMapper.selectById(songId);
        if (song == null) return Result.error(MessageConstant.SONG + MessageConstant.NOT_FOUND);
        String cover = song.getCoverUrl();
        song.setCoverUrl(coverUrl);
        if (songMapper.updateById(song) == 0) {
            return Result.error(MessageConstant.UPDATE + MessageConstant.FAILED);
        }
        if (cover != null && !cover.isEmpty() && !cover.equals(coverUrl)) {
            minioService.deleteFile(cover);
        }

        return Result.success(MessageConstant.UPDATE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "songCache", allEntries = true)
    public Result updateSongAudio(Long songId, String audioUrl, String duration) {
        Song song = songMapper.selectById(songId);
        String audio = song.getAudioUrl();
        if (audio != null && !audio.isEmpty()) {
            minioService.deleteFile(audio);
        }

        song.setAudioUrl(audioUrl).setDuration(duration);
        if (songMapper.updateById(song) == 0) {
            return Result.error(MessageConstant.UPDATE + MessageConstant.FAILED);
        }

        return Result.success(MessageConstant.UPDATE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "songCache", allEntries = true)
    public Result deleteSong(Long songId) {
        Song song = songMapper.selectById(songId);
        if (song == null) {
            return Result.error(MessageConstant.SONG + MessageConstant.NOT_FOUND);
        }
        String cover = song.getCoverUrl();
        String audio = song.getAudioUrl();

        if (songMapper.deleteById(songId) == 0) {
            return Result.error(MessageConstant.DELETE + MessageConstant.FAILED);
        }
        if (cover != null && !cover.isEmpty()) {
            minioService.deleteFile(cover);
        }
        if (audio != null && !audio.isEmpty()) {
            minioService.deleteFile(audio);
        }

        return Result.success(MessageConstant.DELETE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "songCache", allEntries = true)
    public Result deleteSongs(List<Long> songIds) {
        List<Song> songs = songMapper.selectByIds(songIds);
        List<String> coverUrlList = songs.stream()
                .map(Song::getCoverUrl)
                .filter(coverUrl -> coverUrl != null && !coverUrl.isEmpty())
                .distinct()
                .toList();
        List<String> audioUrlList = songs.stream()
                .map(Song::getAudioUrl)
                .filter(audioUrl -> audioUrl != null && !audioUrl.isEmpty())
                .toList();
        if (songMapper.deleteByIds(songIds) == 0) {
            return Result.error(MessageConstant.DELETE + MessageConstant.FAILED);
        }
        for (String coverUrl : coverUrlList) {
            minioService.deleteFile(coverUrl);
        }
        for (String audioUrl : audioUrlList) {
            minioService.deleteFile(audioUrl);
        }
        return Result.success(MessageConstant.DELETE + MessageConstant.SUCCESS);
    }

}
