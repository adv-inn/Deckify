import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { control, fetchStatus, play, positionAt, setVolume, type Status, type Target } from "./api";
import Library from "./Library";
import { noticeFor } from "./notice";
import { PlaybackContext } from "./playback";
import Player from "./Player";

const UNREACHABLE = "Deckify is not responding. Check in Decky that the plugin is running.";

/** The backend's status, and a way to run a command and show what it did. */
function useBackend(onError: (message: string) => void) {
  const [status, setStatus] = useState<Status | null>(null);
  const [isReachable, setReachable] = useState(true);
  const running = useRef(0);

  const refresh = useCallback(async () => {
    try {
      setStatus(await fetchStatus());
      setReachable(true);
    } catch {
      setReachable(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    // A poll during a command would bring back the state from before it
    const timer = setInterval(() => running.current || refresh(), 3000);
    return () => clearInterval(timer);
  }, [refresh]);

  const run = useCallback(
    async (command: Promise<unknown>) => {
      running.current++;
      try {
        await command;
      } catch (error) {
        onError((error as Error).message);
      } finally {
        running.current--;
      }
      await refresh();
    },
    [onError, refresh],
  );

  return { status, setStatus, isReachable, run };
}

export default function App() {
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState<string>();
  const { status, setStatus, isReachable, run } = useBackend(setMessage);

  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(null), 5000);
    return () => clearTimeout(timer);
  }, [message]);

  const toggle = () => {
    if (!status) return;
    const now = Date.now();
    setStatus({ ...status, is_playing: !status.is_playing, position_ms: positionAt(status, now), received_at: now });
    run(control(status.is_playing ? "pause" : "play"));
  };

  const start = useCallback(
    async (target: Target) => {
      setPending(target.uri ?? target.context_uri);
      await run(play(target));
      setPending(undefined);
    },
    [run],
  );

  const currentId = status?.track?.track_id;
  const playback = useMemo(() => ({ currentId, pending, start }), [currentId, pending, start]);

  return (
    <PlaybackContext.Provider value={playback}>
      <div className="stage">
        <Player
          status={status}
          onToggle={toggle}
          onSkip={(to) => run(control(to))}
          onVolume={(value) => run(setVolume(value))}
        />
        <Library
          authenticated={status?.authenticated ?? true}
          notice={isReachable ? status && noticeFor(status) : UNREACHABLE}
        />
      </div>
      <div role="status" className="pointer-events-none fixed inset-x-0 bottom-6 z-20 grid place-items-center px-6">
        {message && <p className="max-w-lg rounded bg-ink px-5 py-3 font-semibold text-room">{message}</p>}
      </div>
    </PlaybackContext.Provider>
  );
}
