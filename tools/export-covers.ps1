# One-time artwork export for tracks linked to this installation. No playback or edits.
$ErrorActionPreference = 'Stop'
$private = Join-Path (Split-Path -Parent $PSScriptRoot) '.local'
$folder = Join-Path $private 'album-import'
$tracks = $null
$itunes = $null
$rows = @(Import-Csv -LiteralPath (Join-Path $private 'inventory.csv') -Encoding UTF8 |
    Where-Object { $_.song_id })
if (!$rows.Count) { throw 'Import the recordings first.' }
if (!(Test-Path -LiteralPath $folder)) {
    New-Item -Path $folder -ItemType Directory | Out-Null
}
if ((Get-Item -LiteralPath $folder).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Expected a local directory.'
}
$exported = 0
$skipped = 0
$failed = 0
try {
    $itunes = New-Object -ComObject iTunes.Application
    $tracks = $itunes.LibraryPlaylist.Tracks
    foreach ($row in $rows) {
        $key = $row.persistent_id
        if ($key -cnotmatch '^[0-9A-F]{16}$') { throw 'Invalid persistent ID.' }
        $path = Join-Path $folder ($key + '.image')
        if (Test-Path -LiteralPath $path) { $skipped++; continue }
        try {
            $upper = [Convert]::ToInt32($key.Substring(0,8),16)
            $lower = [Convert]::ToInt32($key.Substring(8),16)
            $track = $tracks.ItemByPersistentID($upper,$lower)
            if (!$track -or $track.Artwork.Count -lt 1) { $failed++; continue }
            $track.Artwork.Item(1).SaveArtworkToFile($path)
            $exported++
        } catch {
            $failed++
        }
        if (($exported + $failed) % 200 -eq 0) {
            Write-Output "Processed $($exported + $failed) tracks"
        }
    }
    Write-Output "Exported $exported, already present $skipped, unavailable $failed"
} finally {
    if ($tracks) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($tracks) }
    if ($itunes) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($itunes) }
}
