"""Check the local HTTP and media paths without provider calls, log files or account changes."""
import httpx

API = "http://127.0.0.1:8080/song"


def main():
    with httpx.Client(timeout=20, trust_env=False) as client:
        client.get("http://127.0.0.1:8091/health").raise_for_status()
        for intent in ("", "Jazz"):
            response = client.post(f"{API}/discover", json={"intent": intent})
            response.raise_for_status()
            result = response.json()
            assert result["code"] == 0 and result["data"]["mode"] == "content"
            songs = result["data"]["songs"]
            assert len(songs) == len({s["songId"] for s in songs}) == 10
            assert all(s["audioUrl"] and s["recommendationReason"] for s in songs)
            assert client.head(songs[0]["audioUrl"]).status_code == 200
        assert client.post(f"{API}/discover", json={"intent": "x" * 201}).status_code == 400
        assert client.post(f"{API}/discover", json={"intent": ""},
                           headers={"Authorization": "invalid"}).status_code == 401
        assert client.post(f"{API}/listening-event",
                           json={"songId": 1, "eventId": "0" * 32, "listenedSeconds": 30}).status_code == 401
    print("Guest mix, Jazz, media headers, input validation and access checks passed.")


if __name__ == "__main__":
    main()
