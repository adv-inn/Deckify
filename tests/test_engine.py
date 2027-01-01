import asyncio
import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_token_refresh import main

LOADED = b"[INFO  librespot_playback::player] <Song> (328600 ms) loaded\n"
REFUSED = b"[ERROR librespot_core::audio_key] error audio key 0 1\n"


class EngineCase(unittest.IsolatedAsyncioTestCase):
    """A plugin whose files live in a temporary directory and whose events are recorded."""

    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("SOLOIST_DIR", "SOLOIST_BIN", "SOLOIST_DATA_DIR", "LIBRESPOT_CREDENTIALS",
                     "CACHE_DIR", "ENGINE_LOG_FILE", "ENGINE_PID_FILE"):
            self.enterContext(patch.object(main, name, str(self.directory / name.lower())))
        self.enterContext(patch.object(main, "SOLOIST_BIN", str(self.directory / "soloist_dir/soloist")))
        self.emit = self.enterContext(patch.object(main.decky, "emit", new_callable=AsyncMock))
        self.save = self.enterContext(patch.object(main, "_save_settings"))
        self.plugin = main.Plugin()
        self.plugin._settings = {**main.DEFAULT_SETTINGS, "device_name": "Living Room"}

    def states(self):
        return [call.args[1]["state"] for call in self.emit.await_args_list
                if call.args[0] == "engine_status"]


class AudioRefusalTests(EngineCase):
    def refused(self, log):
        Path(main.ENGINE_LOG_FILE).write_bytes(log)
        return main._audio_refused()

    def test_repeated_refusals_without_a_loaded_track(self):
        self.assertTrue(self.refused(LOADED + REFUSED + b"Skipping to next track\n" + REFUSED))

    def test_single_or_recovered_refusals_are_tolerated(self):
        for log in [b"", LOADED, REFUSED, REFUSED + LOADED + REFUSED, REFUSED * 5 + LOADED]:
            with self.subTest(log=log):
                self.assertFalse(self.refused(log))

    def test_only_the_recent_log_counts(self):
        self.assertFalse(self.refused(REFUSED * 2 + b"." * 9000))

    async def test_librespot_is_stopped_instead_of_skipping_through_the_queue(self):
        Path(main.ENGINE_LOG_FILE).write_bytes(REFUSED * 2)
        process = Mock(pid=1, poll=Mock(return_value=None))

        def spawn():
            self.plugin._process = process

        with patch.object(main, "_spotify_reachable", AsyncMock(return_value=True)), \
                patch.object(self.plugin, "_spawn_engine", side_effect=spawn) as spawned:
            await self.plugin._run_engine()
        process.terminate.assert_called_once()
        spawned.assert_called_once()
        self.assertEqual(self.states(), ["refused"])


class SupervisionTests(EngineCase):
    def setUp(self):
        super().setUp()
        Path(main.ENGINE_LOG_FILE).write_bytes(b"")
        Path(main.LIBRESPOT_CREDENTIALS).write_text("{}")
        self.reachable = self.enterContext(
            patch.object(main, "_spotify_reachable", AsyncMock(return_value=True)))
        self.spawn = self.enterContext(patch.object(self.plugin, "_spawn_engine"))
        self.watch = self.enterContext(patch.object(self.plugin, "_watch_engine", AsyncMock()))
        self.sleep = self.enterContext(patch.object(main.asyncio, "sleep", AsyncMock()))

    async def test_repeated_crashes_back_off_and_then_give_up(self):
        self.watch.return_value = 1
        await self.plugin._run_engine()
        self.assertEqual(self.spawn.call_count, main.ENGINE_MAX_RESTARTS + 1)
        self.assertEqual([call.args[0] for call in self.sleep.await_args_list], [2, 4, 8, 16, 30])
        self.assertEqual(self.plugin._engine_state, "failed")
        self.assertIn("librespot keeps stopping (code 1)", self.plugin._engine_error)
        self.assertTrue(Path(main.LIBRESPOT_CREDENTIALS).exists())

    async def test_a_refused_login_is_dropped_so_that_the_device_can_be_connected_again(self):
        Path(main.ENGINE_LOG_FILE).write_bytes(b"Permission denied { Login failed with reason: Bad credentials }\n")
        self.watch.side_effect = [1, main.AudioRefused]
        await self.plugin._run_engine()
        self.assertEqual(self.spawn.call_count, 2)
        self.assertFalse(Path(main.LIBRESPOT_CREDENTIALS).exists())

    async def test_waking_up_restarts_without_counting_as_a_crash(self):
        self.watch.side_effect = [None] * 10 + [main.AudioRefused]
        await self.plugin._run_engine()
        self.assertEqual(self.spawn.call_count, 11)
        self.sleep.assert_not_awaited()

    async def test_engine_is_not_started_while_offline(self):
        self.reachable.side_effect = [False, False, True]
        self.watch.side_effect = main.AudioRefused
        await self.plugin._run_engine()
        self.spawn.assert_called_once()
        self.assertEqual(self.states(), ["offline", "refused"])

    async def test_expired_soloist_is_replaced_by_the_latest_build(self):
        self.plugin._settings["engine"] = "soloist"
        self.watch.side_effect = [main.SOLOIST_EXPIRED, RuntimeError("done")]
        with patch.object(main, "_install_soloist") as install:
            await self.plugin._run_engine()
        install.assert_called_once()
        self.assertEqual(self.states(), ["installing", "starting", "failed"])

    async def test_stopping_cancels_supervision(self):
        self.watch.side_effect = asyncio.Event().wait
        await self.plugin.start_engine()
        task = self.plugin._engine_task
        await asyncio.wait({task}, timeout=0.01)
        await self.plugin.stop_engine()
        self.assertTrue(task.cancelled())
        self.assertEqual(self.states(), ["starting", "off"])

    async def test_unloading_signals_the_engine_before_waiting_for_anything(self):
        self.plugin._process = engine = Mock(poll=Mock(return_value=None))
        self.plugin._engine_task = asyncio.create_task(asyncio.sleep(60))
        unloading = self.plugin._unload()
        unloading.send(None)  # runs up to the first real await
        engine.terminate.assert_called_once()
        unloading.close()


class WatchTests(EngineCase):
    async def watch(self, tick_seconds):
        clock = iter([0, tick_seconds, 100, 101])
        self.plugin._process = Mock(poll=Mock(side_effect=[None, 1]), returncode=1)
        with patch.object(self.plugin, "_check_engine", AsyncMock()), \
                patch.object(main.asyncio, "sleep", AsyncMock()), \
                patch.object(main, "time", SimpleNamespace(time=lambda: next(clock))):
            return await self.plugin._watch_engine()

    async def test_a_long_tick_means_the_system_slept(self):
        self.assertIsNone(await self.watch(120))

    async def test_an_exit_is_reported_with_its_code(self):
        self.assertEqual(await self.watch(3), 1)

    async def test_soloist_is_only_unpaired_once_it_answers(self):
        self.plugin._settings["engine"] = "soloist"
        self.plugin._engine_state = "starting"
        with patch.object(main, "_soloist_ctl", AsyncMock(side_effect=[2, 3, 0])) as ctl:
            for expected in ["starting", "pairing", "ready", "ready"]:
                await self.plugin._check_engine()
                self.assertEqual(self.plugin._engine_state, expected)
        self.assertEqual(ctl.await_count, 3)


class SoloistSetupTests(EngineCase):
    KEY = "sk-Secret+Key/123="

    def archive(self, **files):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            for name, body in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(body)
                tar.addfile(info, io.BytesIO(body))
        buffer.seek(0)
        return buffer

    def install(self, archive, **version_check):
        with patch.object(main.urllib.request, "urlopen", return_value=archive), \
                patch.object(main.subprocess, "run", **version_check):
            main._install_soloist()

    def test_only_the_binary_is_unpacked(self):
        self.install(self.archive(**{"../escape": b"x", "CHANGELOG.md": b"x", "soloist": b"binary"}))
        self.assertEqual(Path(main.SOLOIST_BIN).read_bytes(), b"binary")
        self.assertEqual([path.name for path in Path(main.SOLOIST_DIR).iterdir()], ["soloist"])
        self.assertFalse((self.directory / "escape").exists())

    def test_a_broken_download_keeps_the_working_build(self):
        self.install(self.archive(soloist=b"working"))
        with self.assertRaises(OSError):
            self.install(self.archive(soloist=b"broken"), side_effect=OSError("exec format error"))
        self.assertEqual(Path(main.SOLOIST_BIN).read_bytes(), b"working")
        with self.assertRaises(RuntimeError):
            self.install(self.archive(readme=b"no binary"))

    def test_key_reaches_soloist_without_appearing_in_its_arguments(self):
        echo = [sys.executable, "-c", "import sys; sys.exit(sys.stdin.read() != 'sk-Secret+Key/123=\\n')"]
        real_run = main.subprocess.run
        with patch.object(main.subprocess, "run") as run:
            run.side_effect = lambda args, **options: real_run(echo, **options)
            main._save_soloist_key(self.KEY)
        self.assertNotIn(self.KEY, " ".join(run.call_args.args[0]))

    async def test_setup_switches_engine_and_keeps_the_key_out_of_settings_and_logs(self):
        main.decky.logger.reset_mock()
        with patch.object(main, "_install_soloist"), patch.object(main, "_save_soloist_key") as save_key, \
                patch.object(self.plugin, "start_engine", AsyncMock()) as start:
            await self.plugin._setup_soloist(self.KEY)
        save_key.assert_called_once_with(self.KEY)
        start.assert_awaited_once()
        self.assertEqual(self.plugin._settings["engine"], "soloist")
        for recorded in (self.plugin._settings, main.decky.logger.mock_calls, self.emit.mock_calls):
            self.assertNotIn(self.KEY, str(recorded))

    async def test_failed_setup_keeps_the_previous_engine(self):
        with patch.object(main, "_install_soloist", side_effect=OSError("no space left")):
            await self.plugin._setup_soloist(self.KEY)
        self.assertEqual(self.plugin._engine, "librespot")
        self.assertEqual(self.plugin._engine_state, "failed")
        self.assertIn("no space left", self.plugin._engine_error)

    async def test_soloist_cannot_be_selected_before_setup(self):
        for engine in ("soloist", "unknown"):
            with self.subTest(engine=engine):
                self.assertFalse((await self.plugin.use_engine(engine))["ok"])
        self.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
