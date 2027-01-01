import { FaArrowLeft, FaPlay } from "react-icons/fa";
import type { Item, Tile } from "./api";
import { Art, countSongs, ListContent, Placeholders, Rows, Tiles } from "./lists";
import NewRelease from "./NewRelease";
import { usePlayback } from "./playback";
import { navigate, useRoute, type ListView, type Route, type TileKind } from "./route";
import { Results, SearchBox } from "./Search";
import { useList } from "./useList";

interface ListInfo {
  title: string;
  path: string;
  kind?: TileKind;
  empty: string;
}

const LISTS: Record<ListView, ListInfo> = {
  playlists: {
    title: "Playlists",
    path: "/api/playlists",
    kind: "playlist",
    empty: "Playlists you save on Spotify show up here.",
  },
  liked: {
    title: "Liked songs",
    path: "/api/liked-tracks",
    empty: "Songs you like on Spotify show up here.",
  },
  albums: {
    title: "Albums",
    path: "/api/albums",
    kind: "album",
    empty: "Albums you save on Spotify show up here.",
  },
  artists: {
    title: "Artists",
    path: "/api/artists",
    kind: "artist",
    empty: "Artists you follow on Spotify show up here.",
  },
  episodes: {
    title: "Episodes",
    path: "/api/episodes",
    empty: "Podcast episodes you save on Spotify show up here.",
  },
};
const VIEWS = Object.keys(LISTS) as ListView[];
const TABS = [{ view: "library" as const, title: "Library" }, ...VIEWS.map((view) => ({ view, ...LISTS[view] }))];

const CONTENTS: Record<TileKind, (id: string) => string> = {
  playlist: (id) => `/api/playlists/${id}/tracks`,
  album: (id) => `/api/albums/${id}/tracks`,
  artist: (id) => `/api/artists/${id}/albums`,
};

function Tabs({ current }: { current: Route["view"] }) {
  return (
    <nav aria-label="Library" className="strip flex gap-[clamp(12px,1.4vw,24px)] overflow-x-auto">
      {TABS.map(({ view, title }) => (
        <button
          key={view}
          onClick={() => navigate({ view })}
          aria-current={view === current ? "page" : undefined}
          className="tab h-11 shrink-0 font-semibold"
        >
          {title}
        </button>
      ))}
    </nav>
  );
}

/** One list of the library on the overview: its beginning and the way to the rest. */
function Shelf({ view }: { view: ListView }) {
  const { title, path, kind, empty } = LISTS[view];
  const list = useList<Item & Tile>(path);
  const shown = kind ? 12 : 4;
  return (
    <section>
      <header className="mb-1 flex h-11 items-center justify-between">
        <h2 className="text-xl font-bold">{title}</h2>
        {list.total > shown && (
          <button onClick={() => navigate({ view })} className="press h-11 font-semibold text-accent">
            Show all {list.total}
          </button>
        )}
      </header>
      <ListContent
        list={{ ...list, hasMore: false }}
        empty={empty}
        placeholders={<Placeholders count={kind ? 6 : shown} rows={!kind} strip />}
      >
        {(items) =>
          kind ? <Tiles kind={kind} tiles={items.slice(0, shown)} strip /> : <Rows items={items.slice(0, shown)} />
        }
      </ListContent>
    </section>
  );
}

function FullList({ view }: { view: ListView }) {
  const { path, kind, empty } = LISTS[view];
  const list = useList<Item & Tile>(path);
  return (
    <ListContent list={list} empty={empty} placeholders={<Placeholders count={10} rows={!kind} />}>
      {(items) => (kind ? <Tiles kind={kind} tiles={items} /> : <Rows items={items} />)}
    </ListContent>
  );
}

function Detail({ kind, tile }: { kind: TileKind; tile: Tile }) {
  const list = useList<Item & Tile>(CONTENTS[kind](tile.id));
  const { start } = usePlayback();
  const isArtist = kind === "artist";
  const facts = [tile.artist, tile.track_count !== undefined && countSongs(tile.track_count)].filter(Boolean);
  return (
    <>
      <header className="mb-6 flex items-center gap-6">
        <Art url={tile.image_url} round={isArtist} className="size-40" />
        <div className="min-w-0">
          <button onClick={() => history.back()} className="press flex h-11 items-center gap-2 text-ink-soft">
            <FaArrowLeft /> Back
          </button>
          <h1 className="line-clamp-2 text-3xl leading-tight font-bold">{tile.name}</h1>
          <p className="truncate text-ink-soft">{facts.join(", ")}</p>
          {tile.uri && (
            <button
              onClick={() => start({ context_uri: tile.uri! })}
              className="press mt-3 flex h-11 items-center gap-2 rounded bg-ink px-5 font-bold text-room"
            >
              <FaPlay size={13} /> Play
            </button>
          )}
        </div>
      </header>
      <ListContent
        list={list}
        empty={isArtist ? "Spotify lists no albums for this artist." : "There are no songs in here yet."}
        placeholders={<Placeholders count={6} rows={!isArtist} />}
      >
        {(items) => (isArtist ? <Tiles kind="album" tiles={items} /> : <Rows items={items} />)}
      </ListContent>
    </>
  );
}

function View({ route }: { route: Route }) {
  if (route.view === "library") return <div className="space-y-5">{VIEWS.map((view) => <Shelf key={view} view={view} />)}</div>;
  if (route.view === "search") return <Results query={route.query.trim()} />;
  if ("tile" in route) return <Detail key={route.tile.id} kind={route.view} tile={route.tile} />;
  return <FullList key={route.view} view={route.view} />;
}

export default function Library({ authenticated, notice }: { authenticated: boolean; notice: string | null }) {
  const route = useRoute();
  return (
    <main className="min-w-0 px-7 pb-10">
      <div className="sticky top-0 z-10 -mx-7 bg-room px-7 pt-4 pb-3">
        <div className="flex gap-4">
          <Tabs current={route.view} />
          <SearchBox query={route.view === "search" ? route.query : ""} />
        </div>
      </div>
      {notice && <p className="mb-4 rounded bg-slab px-4 py-3">{notice}</p>}
      <NewRelease />
      {authenticated ? (
        <View route={route} />
      ) : (
        <section className="max-w-md py-10">
          <h1 className="mb-3 text-3xl font-bold">Connect your Spotify account</h1>
          <p>Open the Quick Access menu, go to Deckify and choose Connect Spotify. Your library then shows up here.</p>
        </section>
      )}
    </main>
  );
}
