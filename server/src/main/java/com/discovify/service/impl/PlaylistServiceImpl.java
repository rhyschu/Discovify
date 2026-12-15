package com.discovify.service.impl;

import com.discovify.constant.JwtClaimsConstant;
import com.discovify.constant.MessageConstant;
import com.discovify.enumeration.LikeStatusEnum;
import com.discovify.mapper.PlaylistMapper;
import com.discovify.mapper.AdminMapper;
import com.discovify.mapper.UserMapper;
import com.discovify.util.ThreadLocalUtil;
import com.discovify.mapper.UserFavoriteMapper;
import com.discovify.model.dto.PlaylistAddDTO;
import com.discovify.model.dto.PlaylistDTO;
import com.discovify.model.dto.PlaylistUpdateDTO;
import com.discovify.model.entity.Playlist;
import com.discovify.model.entity.UserFavorite;
import com.discovify.model.vo.PlaylistDetailVO;
import com.discovify.model.vo.PlaylistVO;
import com.discovify.model.vo.SongVO;
import com.discovify.result.PageResult;
import com.discovify.result.Result;
import com.discovify.service.IPlaylistService;
import com.discovify.service.MinioService;
import com.discovify.util.TypeConversionUtil;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.core.metadata.IPage;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import org.springframework.beans.BeanUtils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.cache.annotation.CacheConfig;
import org.springframework.cache.annotation.CacheEvict;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

@Service
@CacheConfig(cacheNames = "playlistCache")
public class PlaylistServiceImpl extends ServiceImpl<PlaylistMapper, Playlist> implements IPlaylistService {

    @Autowired
    private PlaylistMapper playlistMapper;
    @Autowired
    private UserMapper userMapper;
    @Autowired
    private AdminMapper adminMapper;
    @Autowired
    private UserFavoriteMapper userFavoriteMapper;
    @Autowired
    private MinioService minioService;

    private boolean managed(Long id) {
        return playlistMapper.selectCount(new QueryWrapper<Playlist>()
                .eq("owner_id", adminMapper.ownerId()).eq("id", id)) == 1;
    }

    @Override
    public Result<PageResult<PlaylistVO>> getAllPlaylists(PlaylistDTO playlistDTO) {
        Page<Playlist> page = new Page<>(playlistDTO.getPageNum(), playlistDTO.getPageSize());
        QueryWrapper<Playlist> queryWrapper = new QueryWrapper<>();
        if (playlistDTO.getTitle() != null) {
            queryWrapper.like("title", playlistDTO.getTitle());
        }
        if (playlistDTO.getStyle() != null) {
            queryWrapper.eq("style", playlistDTO.getStyle());
        }

        queryWrapper.eq("is_public", true).orderByDesc("id");
        IPage<Playlist> playlistPage = playlistMapper.selectPage(page, queryWrapper);
        if (playlistPage.getRecords().size() == 0) {
            return Result.success(MessageConstant.DATA_NOT_FOUND, new PageResult<>(0L, null));
        }
        var owners = userMapper.selectByIds(playlistPage.getRecords().stream()
                .map(Playlist::getOwnerId).distinct().toList()).stream()
                .collect(Collectors.toMap(u -> u.getUserId(), u -> u.getUsername()));
        List<PlaylistVO> playlistVOList = playlistPage.getRecords().stream()
                .map(playlist -> {
                    PlaylistVO playlistVO = new PlaylistVO();
                    BeanUtils.copyProperties(playlist, playlistVO);
                    playlistVO.setCreator(owners.get(playlist.getOwnerId()));
                    return playlistVO;
                }).toList();

        return Result.success(new PageResult<>(playlistPage.getTotal(), playlistVOList));
    }

    @Override
    public Result<PageResult<Playlist>> getAllPlaylistsInfo(PlaylistDTO playlistDTO) {
        Page<Playlist> page = new Page<>(playlistDTO.getPageNum(), playlistDTO.getPageSize());
        QueryWrapper<Playlist> queryWrapper = new QueryWrapper<>();
        if (playlistDTO.getTitle() != null) {
            queryWrapper.like("title", playlistDTO.getTitle());
        }
        if (playlistDTO.getStyle() != null) {
            queryWrapper.eq("style", playlistDTO.getStyle());
        }
        queryWrapper.eq("owner_id", adminMapper.ownerId()).orderByDesc("id");

        IPage<Playlist> playlistPage = playlistMapper.selectPage(page, queryWrapper);
        if (playlistPage.getRecords().size() == 0) {
            return Result.success(MessageConstant.DATA_NOT_FOUND, new PageResult<>(0L, null));
        }

        return Result.success(new PageResult<>(playlistPage.getTotal(), playlistPage.getRecords()));
    }

    @Override
    public Result<PlaylistDetailVO> getPlaylistDetail(Long playlistId) {
        Map<String, Object> viewer = ThreadLocalUtil.get();
        Long userId = viewer == null ? null : TypeConversionUtil.toLong(viewer.get(JwtClaimsConstant.USER_ID));
        PlaylistDetailVO playlistDetailVO = playlistMapper.getPlaylistDetailById(playlistId, userId);
        if (playlistDetailVO == null) return Result.error("Playlist not found.");
        List<SongVO> songVOList = playlistDetailVO.getSongs();
        songVOList.forEach(songVO -> songVO.setLikeStatus(LikeStatusEnum.DEFAULT.getId()));
        playlistDetailVO.setLikeStatus(LikeStatusEnum.DEFAULT.getId());
        if (userId != null) {
            if (userFavoriteMapper.selectCount(new QueryWrapper<UserFavorite>()
                    .eq("user_id", userId).eq("type", 1).eq("playlist_id", playlistId)) > 0) {
                playlistDetailVO.setLikeStatus(LikeStatusEnum.LIKE.getId());
            }
            Set<Long> favoriteSongIds = userFavoriteMapper.selectList(new QueryWrapper<UserFavorite>()
                    .eq("user_id", userId).eq("type", 0)).stream()
                    .map(UserFavorite::getSongId).collect(Collectors.toSet());
            songVOList.stream().filter(song -> favoriteSongIds.contains(song.getSongId()))
                    .forEach(song -> song.setLikeStatus(LikeStatusEnum.LIKE.getId()));
        }
        return Result.success(playlistDetailVO);
    }

    @Override
    public Result<Long> getAllPlaylistsCount(String style) {
        QueryWrapper<Playlist> queryWrapper = new QueryWrapper<>();
        if (style != null) {
            queryWrapper.eq("style", style);
        }

        queryWrapper.eq("owner_id", adminMapper.ownerId());
        return Result.success(playlistMapper.selectCount(queryWrapper));
    }

    @Override
    @CacheEvict(cacheNames = "playlistCache", allEntries = true)
    public Result addPlaylist(PlaylistAddDTO playlistAddDTOO) {
        QueryWrapper<Playlist> queryWrapper = new QueryWrapper<>();
        queryWrapper.eq("owner_id", adminMapper.ownerId()).eq("title", playlistAddDTOO.getTitle());
        if (playlistMapper.selectCount(queryWrapper) > 0) {
            return Result.error(MessageConstant.PLAYLIST + MessageConstant.ALREADY_EXISTS);
        }

        Playlist playlist = new Playlist();
        BeanUtils.copyProperties(playlistAddDTOO, playlist);
        playlist.setOwnerId(adminMapper.ownerId()).setPublished(true);
        playlistMapper.insert(playlist);

        return Result.success(MessageConstant.ADD + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "playlistCache", allEntries = true)
    public Result updatePlaylist(PlaylistUpdateDTO playlistUpdateDTO) {
        Long playlistId = playlistUpdateDTO.getPlaylistId();

        if (!managed(playlistId)) return Result.error("Playlist not found.");
        if (playlistMapper.selectCount(new QueryWrapper<Playlist>().eq("owner_id", adminMapper.ownerId())
                .eq("title", playlistUpdateDTO.getTitle()).ne("id", playlistId)) > 0) {
            return Result.error("Playlist title already exists.");
        }
        Playlist playlist = new Playlist();
        BeanUtils.copyProperties(playlistUpdateDTO, playlist);
        if (playlistMapper.updateById(playlist) == 0) {
            return Result.error(MessageConstant.UPDATE + MessageConstant.FAILED);
        }

        return Result.success(MessageConstant.UPDATE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "playlistCache", allEntries = true)
    public Result updatePlaylistCover(Long playlistId, String coverUrl) {
        if (!managed(playlistId)) return Result.error("Playlist not found.");
        Playlist playlist = playlistMapper.selectById(playlistId);
        String cover = playlist.getCoverUrl();
        if (cover != null && !cover.isEmpty() && cover.contains("/artwork/")) {
            minioService.deleteFile(cover);
        }

        playlist.setCoverUrl(coverUrl);
        if (playlistMapper.updateById(playlist) == 0) {
            return Result.error(MessageConstant.UPDATE + MessageConstant.FAILED);
        }

        return Result.success(MessageConstant.UPDATE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "playlistCache", allEntries = true)
    public Result deletePlaylist(Long playlistId) {
        if (!managed(playlistId)) return Result.error("Playlist not found.");
        Playlist playlist = playlistMapper.selectById(playlistId);
        if (playlist == null) {
            return Result.error(MessageConstant.PLAYLIST + MessageConstant.NOT_FOUND);
        }
        String coverUrl = playlist.getCoverUrl();
        if (coverUrl != null && !coverUrl.isEmpty() && coverUrl.contains("/artwork/")) {
            minioService.deleteFile(coverUrl);
        }
        if (playlistMapper.deleteById(playlistId) == 0) {
            return Result.error(MessageConstant.DELETE + MessageConstant.FAILED);
        }

        return Result.success(MessageConstant.DELETE + MessageConstant.SUCCESS);
    }

    @Override
    @CacheEvict(cacheNames = "playlistCache", allEntries = true)
    public Result deletePlaylists(List<Long> playlistIds) {
        if (playlistIds.isEmpty() || !playlistIds.stream().allMatch(this::managed))
            return Result.error("Playlist not found.");
        List<Playlist> playlists = playlistMapper.selectByIds(playlistIds);
        List<String> coverUrlList = playlists.stream()
                .map(Playlist::getCoverUrl)
                .filter(coverUrl -> coverUrl != null && coverUrl.contains("/artwork/"))
                .toList();
        for (String coverUrl : coverUrlList) {
            minioService.deleteFile(coverUrl);
        }
        if (playlistMapper.deleteByIds(playlistIds) == 0) {
            return Result.error(MessageConstant.DELETE + MessageConstant.FAILED);
        }

        return Result.success(MessageConstant.DELETE + MessageConstant.SUCCESS);
    }

}
