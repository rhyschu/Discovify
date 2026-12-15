package com.discovify.controller;

import com.discovify.model.dto.PlaylistDTO;
import com.discovify.model.vo.PlaylistDetailVO;
import com.discovify.model.vo.PlaylistVO;
import com.discovify.result.PageResult;
import com.discovify.result.Result;
import com.discovify.service.IPlaylistService;
import jakarta.validation.Valid;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/playlist")
public class PlaylistController {

    @Autowired
    private IPlaylistService playlistService;

    @PostMapping("/getAllPlaylists")
    public Result<PageResult<PlaylistVO>> getAllPlaylists(@RequestBody @Valid PlaylistDTO playlistDTO) {
        return playlistService.getAllPlaylists(playlistDTO);
    }

    @GetMapping("/getPlaylistDetail/{id}")
    public Result<PlaylistDetailVO> getPlaylistDetail(@PathVariable("id") Long playlistId) {
        return playlistService.getPlaylistDetail(playlistId);
    }

}
