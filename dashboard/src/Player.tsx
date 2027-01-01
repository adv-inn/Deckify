import { useEffect, useRef, useState, type CSSProperties } from "react";
import { FaPause, FaPlay, FaSpotify, FaStepBackward, FaStepForward, FaVolumeUp } from "react-icons/fa";
import { positionAt, type Status } from "./api";
import { useCover } from "./tone";
import { formatMs } from "./utils";

interface PlayerProps {
  status: Status | null;
  onToggle: () => void;
  onSkip: (to: "next" | "previous") => void;
  onVolume: (value: number) => Promise<void>;
}

function Logo() {
  return (
    <svg viewBox="0 0 128 128" className="w-1/3" aria-hidden>
      <g fill="none" stroke="var(--accent)" transform="matrix(1 0 -.085 1 5.44 0)">
        <path strokeWidth="18" d="M15 20H61a44 44 0 0 1 0 88H15" />
        <g strokeLinecap="round">
          <path strokeWidth="14" d="M22 46Q50 39 78 52" />
          <path strokeWidth="13" d="M22 67Q46 60 69 72" />
          <path strokeWidth="12" d="M22 87Q39 81 56 89" />
        </g>
      </g>
    </svg>
  );
}

/** The current time, renewed every second. */
function useNow(): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const IDLE = { name: "Nothing is playing", artist: "Pick something from your library.", album: "", duration_ms: 0 };

/** What is playing. The panel itself is the progress bar: it fills up from left to right. */
function NowPlaying({ status }: { status: Status | null }) {
  const now = useNow();
  const { name, artist, album, duration_ms: duration } = status?.track ?? IDLE;
  const position = status ? positionAt(status, now) : 0;
  return (
    <section aria-label="Now playing" className="now-playing relative overflow-hidden rounded bg-slab">
      <div
        role="progressbar"
        aria-label="Position in the song"
        aria-valuemax={Math.round(duration / 1000)}
        aria-valuenow={Math.round(position / 1000)}
        aria-valuetext={formatMs(position)}
        className="absolute inset-0 origin-left bg-fill"
        style={{ transform: `scaleX(${position / (duration || 1)})` }}
      />
      <div className="now-playing-text relative flex h-full flex-col px-4 py-3">
        <div className="track-lines min-h-0 flex-1">
          <h1 title={name} className="track-name font-bold">
            {name}
          </h1>
          <p title={artist} className="truncate">
            {artist}
          </p>
          <p title={album} className="truncate">
            {album}
          </p>
        </div>
        <div className="flex items-end justify-between font-semibold tabular-nums">
          <span>{duration > 0 && formatMs(position)}</span>
          <FaSpotify size="1.375em" title="Spotify" />
          <span>{duration > 0 && formatMs(duration)}</span>
        </div>
      </div>
    </section>
  );
}

function Volume({ value, onChange }: { value: number | null; onChange: PlayerProps["onVolume"] }) {
  const [draft, setDraft] = useState<number | null>(null); // what the slider shows until Spotify has it
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const shown = draft ?? value ?? 0;

  const change = (next: number) => {
    setDraft(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      await onChange(next);
      setDraft((latest) => (latest === next ? null : latest));
    }, 200);
  };

  return (
    <label className="flex min-w-0 flex-1 items-center gap-3">
      <FaVolumeUp className="shrink-0 @max-2xs:hidden" />
      <input
        type="range"
        aria-label="Volume"
        value={shown}
        disabled={value === null}
        onChange={(event) => change(Number(event.target.value))}
        className="volume w-full min-w-0"
        style={{ "--value": `${shown}%` } as CSSProperties}
      />
    </label>
  );
}

export default function Player({ status, onToggle, onSkip, onVolume }: PlayerProps) {
  const cover = useCover(status?.track?.artwork_url ?? null);
  const isPlaying = status?.is_playing ?? false;
  return (
    <aside className="player">
      {cover ? (
        <img src={cover} alt={`Cover of ${status?.track?.album}`} className="cover rounded-lg object-contain" />
      ) : (
        <div className="cover grid place-items-center rounded-lg bg-slab">
          <Logo />
        </div>
      )}
      <NowPlaying status={status} />
      <div className="controls @container flex items-center gap-2 @max-2xs:gap-1">
        <button onClick={() => onSkip("previous")} aria-label="Previous" className="press grid size-11 shrink-0 place-items-center">
          <FaStepBackward size={20} />
        </button>
        <button
          onClick={onToggle}
          aria-label={isPlaying ? "Pause" : "Play"}
          className="press grid size-16 shrink-0 place-items-center rounded-full bg-ink text-room"
        >
          {isPlaying ? <FaPause size={24} /> : <FaPlay size={24} className="ml-1" />}
        </button>
        <button onClick={() => onSkip("next")} aria-label="Next" className="press mr-2 grid size-11 shrink-0 place-items-center">
          <FaStepForward size={20} />
        </button>
        <Volume value={status?.volume ?? null} onChange={onVolume} />
      </div>
    </aside>
  );
}
