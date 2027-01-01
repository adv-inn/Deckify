import { useEffect, useRef, type ReactNode } from "react";
import { FaMusic, FaUser } from "react-icons/fa";
import type { Item, Tile } from "./api";
import { usePlayback } from "./playback";
import { navigate, type TileKind } from "./route";
import type { List } from "./useList";
import { formatMs } from "./utils";

const GRID = "grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-x-5 gap-y-6";
const STRIP = "strip -mx-7 flex gap-5 overflow-x-auto px-7 *:w-36 *:shrink-0";

export const countSongs = (count: number) => `${count} ${count === 1 ? "song" : "songs"}`;

interface ArtProps {
  url: string | null;
  round?: boolean;
  className: string;
}

export function Art({ url, round, className }: ArtProps) {
  const shape = `shrink-0 bg-slab ${round ? "rounded-full" : "rounded"} ${className}`;
  if (url) return <img src={url} alt="" loading="lazy" className={`object-cover ${shape}`} />;
  const Icon = round ? FaUser : FaMusic;
  return (
    <span className={`grid place-items-center text-ink-soft ${shape}`}>
      <Icon />
    </span>
  );
}

interface TilesProps {
  kind: TileKind;
  tiles: Tile[];
  strip?: boolean;
}

export function Tiles({ kind, tiles, strip }: TilesProps) {
  const isArtist = kind === "artist";
  return (
    <ul className={strip ? STRIP : GRID}>
      {tiles.map((tile, index) => (
        <li key={index}>
          <button
            onClick={() => navigate({ view: kind, tile })}
            className={`press w-full ${isArtist ? "text-center" : "text-left"}`}
          >
            <Art url={tile.image_url} round={isArtist} className="aspect-square w-full" />
            <span className="mt-2 block truncate font-semibold">{tile.name}</span>
            {!isArtist && (
              <span className="block truncate text-sm text-ink-soft">
                {tile.artist ?? countSongs(tile.track_count ?? 0)}
              </span>
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}

function Row({ item, number }: { item: Item; number: number }) {
  const { currentId, pending, start } = usePlayback();
  const isCurrent = item.id === currentId;
  return (
    <button
      onClick={() => start(item)}
      aria-current={isCurrent || undefined}
      aria-busy={pending === item.uri || undefined}
      className="press row flex h-15 w-full items-center gap-4 rounded px-3 text-left"
    >
      {item.image_url ? (
        <Art url={item.image_url} className="size-11" />
      ) : (
        <span className="w-6 shrink-0 text-right text-ink-soft tabular-nums">{number}</span>
      )}
      <span className="min-w-0 flex-1">
        <span className="row-name block truncate font-semibold">{item.name}</span>
        <span className="block truncate text-sm text-ink-soft">{item.artist}</span>
      </span>
      <span className="text-sm text-ink-soft tabular-nums">{formatMs(item.duration_ms)}</span>
    </button>
  );
}

export function Rows({ items }: { items: Item[] }) {
  return (
    <ul className="-mx-3">
      {items.map((item, index) => (
        <li key={index} className="row-slot">
          <Row item={item} number={index + 1} />
        </li>
      ))}
    </ul>
  );
}

export function Placeholders({ count, strip, rows }: { count: number; strip?: boolean; rows?: boolean }) {
  return (
    <ul aria-hidden className={rows ? "" : strip ? STRIP : GRID}>
      {Array.from({ length: count }, (_, index) => (
        <li key={index} className={`placeholder ${rows ? "flex h-15 items-center gap-4" : ""}`}>
          <div className={`rounded bg-slab ${rows ? "size-11" : "aspect-square"}`} />
          <div className={`rounded bg-slab ${rows ? "h-4 w-2/5" : "mt-3 mb-7 h-4 w-3/4"}`} />
        </li>
      ))}
    </ul>
  );
}

export function Problem({ text, onRetry }: { text: string; onRetry: () => void }) {
  return (
    <p role="alert" className="flex flex-wrap items-center gap-x-4 gap-y-2 py-4">
      {text}
      <button onClick={onRetry} className="press h-11 rounded bg-slab px-4 font-semibold">
        Try again
      </button>
    </p>
  );
}

/** Asks for the next page shortly before the end of the list scrolls into view. */
function LoadMore({ onReach }: { onReach: () => void }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => entry.isIntersecting && onReach(), {
      rootMargin: "800px",
    });
    observer.observe(end.current!);
    return () => observer.disconnect();
  }, [onReach]);
  return <div ref={end} />;
}

interface ListContentProps<T> {
  list: List<T>;
  empty: string;
  placeholders: ReactNode;
  children: (items: T[]) => ReactNode;
}

/** A complete list in whatever state it is: loading, empty, failed or growing. */
export function ListContent<T>({ list, empty, placeholders, children }: ListContentProps<T>) {
  const { items, error, hasMore, loadMore } = list;
  return (
    <>
      {items && (items.length ? children(items) : <p className="text-ink-soft">{empty}</p>)}
      {!items && !error && placeholders}
      {error && <Problem text={error} onRetry={loadMore} />}
      {hasMore && !error && <LoadMore key={items?.length} onReach={loadMore} />}
    </>
  );
}
