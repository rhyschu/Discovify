export interface PlaylistSong {
    genres?: string
    songId: number
    songName: string
    artistName: string
    album: string
    duration: string
    coverUrl: string | null
    audioUrl: string
    likeStatus: number
    releaseTime: string | null
}

export interface PlaylistComment {
    commentId: number
    username: string
    userAvatar: string | null
    content: string
    createTime: string
    likeCount: number
}

export interface PlaylistDetail {
    creator: string
    published: boolean
    editable: boolean
    playlistId: number
    title: string
    coverUrl: string | null
    introduction: string
    songs: PlaylistSong[]
    likeStatus: number
    comments: PlaylistComment[]
    isCollected: boolean
}
export interface Song {
    genres?: string
    recommendationReason?: string
    songId: number
    songName: string
    artistName: string
    album: string
    duration: string
    coverUrl: string
    audioUrl: string
    likeStatus: number
    releaseTime: string
}





export interface Comment {
    commentId: number
    username: string
    userAvatar: string | null
    content: string
    createTime: string
    likeCount: number
}

export interface SongDetail {
    genres?: string | null
    songId: number
    songName: string
    artistName: string
    album: string
    lyric: string | null
    duration: string
    coverUrl: string
    audioUrl: string
    releaseTime: string
    likeStatus: boolean | null
    comments: Comment[]
}
