import io
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError

from test_token_refresh import main

DECK = {"id": "deck-id", "name": "Living Room"}
TRACK = {"id": "t1", "name": "Song", "uri": "spotify:track:t1", "duration_ms": 200_000,
         "artists": [{"name": "A"}, {"name": "B"}], "album": {"name": "LP", "uri": "spotify:album:lp", "images": []}}


class PlaybackCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.plugin = main.Plugin()
        self.plugin._settings = {"device_name": "Living Room"}
        self.responses = {}
        self.requests = []
        self.enterContext(patch.object(main, "_spotify_api_request", self.spotify))
        self.enterContext(patch.object(self.plugin, "_ensure_token", AsyncMock(return_value="token")))
        self.confirm = self.enterContext(patch.object(self.plugin, "_poll_after_command", AsyncMock()))
        self.enterContext(patch.object(main.asyncio, "sleep", AsyncMock()))
        self.emit = self.enterContext(patch.object(main.decky, "emit", new_callable=AsyncMock))

    def spotify(self, endpoint, _token, method="GET", params=None, body=None):
        self.requests.append((endpoint, params, body))
        response = self.responses.get(endpoint)
        if isinstance(response, list):
            response = response.pop(0)
        if isinstance(response, int):
            raise HTTPError(endpoint, response, "Failure", {}, io.BytesIO(b'{"error":{"message":"No"}}'))
        return response


class PlayTests(PlaybackCase):
    async def play(self):
        return await self.plugin.play_context("spotify:album:lp", "spotify:track:t1")

    async def test_plays_an_item_within_its_context(self):
        self.assertEqual(await self.play(), {"ok": True})
        self.assertEqual(self.requests, [("me/player/play", None, {
            "context_uri": "spotify:album:lp", "offset": {"uri": "spotify:track:t1"},
        })])
        self.confirm.assert_awaited_once()

    async def test_uses_another_device_when_this_one_is_not_available(self):
        self.responses = {"me/player/play": [404, None], "me/player/devices": {"devices": [{"id": "tv", "name": "TV"}]}}
        self.assertEqual(await self.play(), {"ok": True})
        self.assertEqual(self.requests[-1][1], {"device_id": "tv"})

    async def test_falls_back_to_this_device_when_none_is_active(self):
        self.responses = {"me/player/play": [404, None],
                          "me/player/devices": {"devices": [{"id": "tv", "name": "TV"}, DECK]}}
        self.assertEqual(await self.play(), {"ok": True})
        self.assertEqual(self.requests[-1][1], {"device_id": "deck-id"})

    async def test_wakes_soloist_when_spotify_does_not_list_it(self):
        self.plugin._settings["engine"] = "soloist"
        self.responses = {"me/player/play": [404, None],
                          "me/player/devices": [{"devices": []}, {"devices": []}, {"devices": [DECK]}]}
        with patch.object(main, "_soloist_ctl", AsyncMock(return_value=0)) as ctl:
            self.assertEqual(await self.play(), {"ok": True})
        ctl.assert_awaited_once_with("activate")

    async def test_explains_how_to_connect_when_the_device_is_unknown(self):
        self.responses = {"me/player/play": 404, "me/player/devices": {"devices": []}}
        for start in (self.play, lambda: self.plugin.control_playback("play")):
            result = await start()
            self.assertFalse(result["ok"])
            self.assertIn("choose Living Room", result["error"])
        self.plugin._engine_state = "pairing"  # librespot can do without the Spotify app
        self.assertIn("Choose Connect this device", (await self.play())["error"])

    async def test_resume_moves_playback_to_this_device(self):
        self.responses = {"me/player/play": 404, "me/player/devices": {"devices": [DECK]}}
        self.assertEqual(await self.plugin.control_playback("play"), {"ok": True})
        self.assertEqual(self.requests[-1], ("me/player", None, {"device_ids": ["deck-id"], "play": True}))

    async def test_spotify_refusals_are_passed_on(self):
        self.responses = {"me/player/play": 403}
        self.assertEqual(await self.play(), {"ok": False, "error": "No"})


class TrackContextTests(PlaybackCase):
    async def test_every_list_tells_where_its_items_play_from(self):
        episode = {"id": "e1", "uri": "spotify:episode:e1", "show": {"name": "Show", "uri": "spotify:show:s"}}
        self.responses = {
            "me": {"id": "user name"},
            "me/tracks": {"items": [{"track": TRACK}, {"track": None}], "total": 2},
            "playlists/p1/items": {"items": [{"item": TRACK}, {"item": None}], "total": 2},
            "albums/lp/tracks": {"items": [{**TRACK, "album": None}], "total": 1},
            "me/episodes": {"items": [{"episode": episode}], "total": 1},
            "search": {"tracks": {"items": [TRACK]}},
        }
        for request, key, context in [
            (self.plugin.get_liked_tracks(), "items", "spotify:user:user%20name:collection"),
            (self.plugin.get_playlist_tracks("p1"), "items", "spotify:playlist:p1"),
            (self.plugin.get_album_tracks("lp"), "items", "spotify:album:lp"),
            (self.plugin.get_saved_episodes(), "items", "spotify:show:s"),
            (self.plugin.search_spotify("song"), "tracks", "spotify:album:lp"),
        ]:
            with self.subTest(context=context):
                result = await request
                self.assertTrue(result["ok"], result)
                self.assertEqual([item["context_uri"] for item in result[key]], [context])


class PagingTests(PlaybackCase):
    async def test_unavailable_rows_do_not_shift_the_next_page(self):
        page = {"items": [{"track": TRACK}, {"track": None}], "total": 120, "limit": 50, "next": "https://..."}
        self.plugin._user_id = "user"
        self.responses = {"me/tracks": [{**page, "offset": 50}, {**page, "offset": 100, "next": None}]}
        self.assertEqual((await self.plugin.get_liked_tracks(50))["next"], 100)
        self.assertIsNone((await self.plugin.get_liked_tracks(100))["next"])

    async def test_followed_artists_continue_at_the_cursor(self):
        artist = {"id": "a50", "name": "Artist", "images": []}
        self.responses = {"me/following": {"artists": {
            "items": [artist], "total": 51, "cursors": {"after": "a50"}}}}
        self.assertEqual((await self.plugin.get_followed_artists())["next"], "a50")
        await self.plugin.get_followed_artists("a50")
        self.assertEqual([params.get("after") for _, params, _ in self.requests], [None, "a50"])

    async def test_hidden_playlists_can_still_be_played(self):
        self.responses = {"playlists/p1/items": 404}
        result = await self.plugin.get_playlist_tracks("p1")
        self.assertFalse(result["ok"])
        self.assertIn("You can still play it", result["error"])


class PositionTests(PlaybackCase):
    def setUp(self):
        super().setUp()
        self.now = 10.0
        self.enterContext(patch.object(main, "time", SimpleNamespace(monotonic=lambda: self.now)))

    async def poll(self, **changes):
        self.responses["me/player"] = {"item": TRACK, "is_playing": True, "progress_ms": 60_000,
                                       "device": {"id": "deck-id", "volume_percent": 40}, **changes}
        await self.plugin._poll_playback()

    async def position_after(self, seconds):
        self.now += seconds
        return (await self.plugin.get_status())["position_ms"]

    async def test_position_advances_between_polls_up_to_the_end(self):
        await self.poll()
        self.assertEqual(await self.position_after(2), 62_000)
        self.assertEqual(await self.position_after(500), 200_000)

    async def test_position_stands_still_while_paused(self):
        await self.poll(is_playing=False)
        self.assertEqual(await self.position_after(30), 60_000)

    async def test_changing_the_volume_does_not_reset_the_position(self):
        await self.poll()
        await self.poll(device={"id": "deck-id", "volume_percent": 80}, progress_ms=63_000)
        status = await self.plugin.get_status()
        self.assertEqual((status["position_ms"], status["volume"]), (63_000, 80))

    async def test_reports_a_volume_set_from_here_once(self):
        await self.plugin.set_volume(35)
        await self.poll(device={"id": "deck-id", "volume_percent": 35})
        volumes = [call.args[1]["volume"] for call in self.emit.await_args_list if "volume" in (call.args[1] or {})]
        self.assertEqual(volumes, [35])


if __name__ == "__main__":
    unittest.main()
