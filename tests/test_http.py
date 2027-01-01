import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

from test_token_refresh import main


class HttpCase(unittest.IsolatedAsyncioTestCase):
    """Talks to a request handler over a real local socket."""

    async def serve(self, handler):
        server = await asyncio.start_server(handler, "127.0.0.1", 0)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        self.port = server.sockets[0].getsockname()[1]
        return server

    async def request(self, *chunks):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        for chunk in chunks:
            writer.write(chunk.encode())
            await writer.drain()
            await asyncio.sleep(0.01)
        response = (await reader.read()).decode()
        writer.close()
        head, _, body = response.partition("\r\n\r\n")
        return int(head.split(" ")[1]), body

    async def post(self, path, body):
        return await self.request(f"POST {path} HTTP/1.1\r\nContent-Length: {len(body)}\r\n\r\n{body}")


class DashboardRequestTests(HttpCase):
    async def test_body_arriving_after_the_headers_is_read_completely(self):
        plugin = main.Plugin()
        body = json.dumps({"context_uri": "spotify:album:lp", "offset_uri": "spotify:track:t1"})
        with patch.object(plugin, "play_context", AsyncMock(return_value={"ok": True})) as play:
            await self.serve(plugin._handle_dashboard_request)
            status, _ = await self.request(
                "POST /api/play HTTP/1.1\r\nHost: localhost\r\ncontent-length:",
                f" {len(body)}\r\n\r\n", body[:20], body[20:],
            )
        self.assertEqual(status, 200)
        play.assert_awaited_once_with("spotify:album:lp", "spotify:track:t1")


class SetupPageTests(HttpCase):
    async def asyncSetUp(self):
        self.plugin = main.Plugin()
        self.plugin._settings = {"device_name": "Mum's <Deck>", "spotify_client_id": '"><script>'}
        self.plugin._oauth_redirect_uri = "https://deck.local:39281/callback"
        self.plugin._setup_server = await self.serve(self.plugin._handle_setup_request)
        self.setup = self.enterContext(patch.object(self.plugin, "_setup_soloist", AsyncMock()))
        self.save = self.enterContext(patch.object(main, "_save_settings"))
        self.enterContext(patch.object(main.decky, "emit", new_callable=AsyncMock))

    async def get(self, path):
        return await self.request(f"GET {path} HTTP/1.1\r\n\r\n")

    async def test_login_page_shows_the_redirect_uri_and_escapes_the_client_id(self):
        status, page = await self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("https://deck.local:39281/callback", page)
        self.assertNotIn("<script>", page)

    async def test_denied_login_can_be_retried_without_scanning_again(self):
        status, page = await self.get("/callback?error=access_denied")
        self.assertEqual(status, 400)
        self.assertIn("access_denied", page)
        self.assertEqual((await self.get("/"))[0], 200)

    async def log_in(self, pairing):
        """Finish the login while this device is not paired yet, and return the page that the phone shows then."""
        self.plugin._engine_state = "pairing"
        with patch.object(main, "_spotify_token_request", return_value={"access_token": "a", "refresh_token": "r"}), \
                patch.object(self.plugin, "_start_api_poll"), \
                patch.object(self.plugin, "start_pairing", AsyncMock(return_value=pairing)):
            status, page = await self.get("/callback?code=login-code")
        self.assertEqual(status, 200)
        self.assertEqual(self.plugin._settings["access_token"], "a")
        return page

    async def test_successful_login_leads_on_to_connecting_this_device(self):
        page = await self.log_in({"ok": True, "landing_url": "https://spotify.com/pair?code=A&b"})
        self.assertIn('href="https://spotify.com/pair?code=A&amp;b"', page)

    async def test_the_spotify_app_remains_the_way_to_pair_without_such_an_address(self):
        for engine, pairing in {"librespot": {"ok": False, "error": "offline"}, "soloist": None}.items():
            with self.subTest(engine=engine):
                self.plugin._settings["engine"] = engine
                self.plugin._setup_server = await self.serve(self.plugin._handle_setup_request)
                self.assertIn("choose <strong>Mum&#x27;s &lt;Deck&gt;</strong>", await self.log_in(pairing))

    async def test_malformed_soloist_keys_are_rejected(self):
        for body in ["", "api_key=", "api_key=+++", "api_key=two+words", "api_key=%E5%AF%86", "api_key=" + "k" * 4097]:
            with self.subTest(body=body[:30]):
                status, page = await self.post("/soloist", body)
                self.assertEqual(status, 400)
                self.assertIn('name="api_key"', page)
        self.setup.assert_not_called()

    async def test_soloist_key_is_decoded_and_never_echoed(self):
        status, page = await self.post("/soloist", "api_key=%20a%2Bb%2Fc%3D%0A")
        self.assertEqual(status, 200)
        self.setup.assert_called_once_with("a+b/c=")
        self.assertNotIn("a+b/c=", page)

    async def test_unknown_paths_do_not_show_a_form(self):
        status, page = await self.get("/favicon.ico")
        self.assertEqual(status, 404)
        self.assertNotIn("<form", page)


if __name__ == "__main__":
    unittest.main()
