import { useEffect, useState } from "react";
import { FaSearch } from "react-icons/fa";
import { search, type SearchResult, type Tile } from "./api";
import { Placeholders, Problem, Rows, Tiles } from "./lists";
import { navigate, type TileKind } from "./route";

const SONGS_SHOWN = 6;
const found = new Map<string, SearchResult>();

export function SearchBox({ query }: { query: string }) {
  const [text, setText] = useState(query);
  const isSearching = query !== "";

  useEffect(() => setText(query), [query]); // follow Back and the tabs

  useEffect(() => {
    if (text === query) return;
    const timer = setTimeout(() => {
      if (text) navigate({ view: "search", query: text }, { replace: isSearching });
      else history.back();
    }, 300);
    return () => clearTimeout(timer);
  }, [text, query, isSearching]);

  return (
    <label className="search relative flex-1">
      <FaSearch className="pointer-events-none absolute top-3.5 left-3.5" />
      <input
        type="search"
        value={text}
        onChange={(event) => setText(event.target.value)}
        aria-label="Search Spotify"
        placeholder="Search"
        className="h-11 w-full rounded bg-slab pr-1 pl-10 placeholder:text-ink-soft"
      />
    </label>
  );
}

function TileSection({ title, kind, tiles }: { title: string; kind: TileKind; tiles: Tile[] }) {
  if (!tiles.length) return null;
  return (
    <section>
      <h2 className="mb-3 text-xl font-bold">{title}</h2>
      <Tiles kind={kind} tiles={tiles} strip />
    </section>
  );
}

export function Results({ query }: { query: string }) {
  const [result, setResult] = useState(() => found.get(query));
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    setError(null);
    const known = found.get(query);
    Promise.resolve(known ?? search(query)).then(
      (next) => {
        found.set(query, next);
        if (current) setResult(next);
      },
      (reason: Error) => current && setError(reason.message),
    );
    return () => {
      current = false;
    };
  }, [query, attempt]);

  if (error) return <Problem text={error} onRetry={() => setAttempt(attempt + 1)} />;
  if (!result) return <Placeholders count={SONGS_SHOWN} rows />;
  const { tracks, artists, albums, playlists } = result;
  if (![tracks, artists, albums, playlists].some((list) => list.length)) {
    return <p>Spotify has nothing for “{query}”. Check the spelling or try fewer words.</p>;
  }
  return (
    <div className="space-y-6">
      {tracks.length > 0 && (
        <section>
          <h2 className="mb-1 text-xl font-bold">Songs</h2>
          <Rows items={tracks.slice(0, SONGS_SHOWN)} />
        </section>
      )}
      <TileSection title="Artists" kind="artist" tiles={artists} />
      <TileSection title="Albums" kind="album" tiles={albums} />
      <TileSection title="Playlists" kind="playlist" tiles={playlists} />
    </div>
  );
}
