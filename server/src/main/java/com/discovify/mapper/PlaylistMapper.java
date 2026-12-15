package com.discovify.mapper;

import com.discovify.model.entity.Playlist;
import com.discovify.model.vo.PlaylistDetailVO;
import com.discovify.model.vo.PlaylistVO;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.baomidou.mybatisplus.core.metadata.IPage;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

import java.util.List;

@Mapper
public interface PlaylistMapper extends BaseMapper<Playlist> {
    PlaylistDetailVO getPlaylistDetailById(@Param("playlistId") Long playlistId, @Param("viewer") Long viewer);

    @Select("SELECT COUNT(*) FROM tb_playlist WHERE id=#{id} AND (is_public=1 OR owner_id=#{viewer})")
    boolean visible(@Param("id") Long id, @Param("viewer") Long viewer);

    IPage<PlaylistVO> getPlaylistsByIds(
            Long userId,
            Page<PlaylistVO> page,
            @Param("playlistIds") List<Long> playlistIds,
            @Param("title") String title,
            @Param("style") String style);
}
