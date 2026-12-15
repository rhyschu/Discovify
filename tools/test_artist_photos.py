from datetime import date
import artist_photos as photos


def test_three_year_boundary_including_leap_day():
    assert not photos.expired('2023-03-01', date(2026, 3, 1))
    assert photos.expired('2023-03-01', date(2026, 3, 2))
    assert photos.expired('2021-02-28', date(2024, 2, 29))


def test_stale_images_use_newer_photos_only_for_same_artist(monkeypatch):
    monkeypatch.setattr(photos, 'expired', lambda value: value < '2023-05-01')
    artists = {'Artist': {'qid': 'Q1', 'photo': 'old.jpg'}}
    main = {'old.jpg': {'updated': '2020-01-01'}}
    others = [{'qid': 'Q2', 'photo': 'wrong.jpg'}, {'qid': 'Q1', 'photo': 'new.jpg'}]
    extra = {'new.jpg': {'updated': '2024-04-01'}, 'wrong.jpg': {'updated': '2026-01-01'}}
    assert dict(photos.choose(artists, main, {}, others, extra))['Artist'] == extra['new.jpg']
    assert dict(photos.choose(artists, main, {}, [], {}))['Artist'] == main['old.jpg']
    main['old.jpg']['updated'] = '2023-06-01'
    assert dict(photos.choose(artists, main, {}, others, extra))['Artist'] == main['old.jpg']


def test_unknown_artists_and_logos_do_not_get_unrelated_photos(monkeypatch):
    def mock_pages(titles):
        yield 'Example', {'qid': 'Q1', 'page': 'Example', 'description': 'French film'}
        yield 'Example (band)', {'qid': 'Q2', 'page': 'Example (band)', 'description': 'Rock band'}
        yield 'Example (singer)', {'qid': 'Q3', 'page': 'Example (singer)', 'description': 'French singer'}
        yield 'Example Two', {'qid': 'Q4', 'page': 'Example Two', 'description': 'Pop duo'}
    monkeypatch.setattr(photos, 'pages', mock_pages)
    assert set(photos.identify(['Example', 'Example Two'])) == {'Example Two'}
    assert not photos.usable('Band_Logo.png')


def test_metadata_rejects_unattributed_images_and_external_hosts(monkeypatch):
    def mock_query(*args, **kwargs):
        for host, author in [('example.org', 'Test'), ('upload.wikimedia.org', ''), ('upload.wikimedia.org','A &amp; B')]:
            yield 'File:Artist.jpg', {'imageinfo': [{
                'url': 'https://' + host + '/file.jpg', 'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Artist.jpg',
                'timestamp': '2025-01-01T00:00:00Z',
                'extmetadata': {'Artist': {'value': author}, 'LicenseShortName': {'value': 'CC BY 4.0'}}
            }]}
    monkeypatch.setattr(photos, 'query', mock_query)
    result = list(photos.metadata(['Artist.jpg']))
    assert len(result) == 1
    assert result[0][1]['author'] == 'A & B'
