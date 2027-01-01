export type EngineState =
  | "off"
  | "starting"
  | "offline"
  | "installing"
  | "pairing"
  | "ready"
  | "refused"
  | "failed";

export interface Status {
  authenticated: boolean;
  engine: {
    engine: "librespot" | "soloist";
    state: EngineState;
    error: string | null;
    device_name: string;
  };
  track: {
    track_id: string;
    name: string;
    artist: string;
    album: string;
    artwork_url: string | null;
    duration_ms: number;
  } | null;
  position_ms: number;
  is_playing: boolean;
  volume: number | null;
  received_at: number;
}

/** Something to play: a whole album, playlist or show, or one of its items. */
export interface Target {
  context_uri: string;
  uri?: string;
}

/** A song or a podcast episode. */
export interface Item extends Target {
  id: string;
  name: string;
  artist: string;
  uri: string;
  duration_ms: number;
  image_url: string | null;
}

/** A playlist, an album or an artist. */
export interface Tile {
  id: string;
  name: string;
  image_url: string | null;
  uri?: string;
  artist?: string;
  track_count?: number;
}

export interface Page<T> {
  items: T[];
  total: number;
  next: number | string | null;
}

export interface SearchResult {
  tracks: Item[];
  artists: Tile[];
  albums: Tile[];
  playlists: Tile[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init).catch(() => {
    throw new Error("Deckify is not responding.");
  });
  const body = await response.json();
  if (!response.ok || body.ok === false) throw new Error(body.error);
  return body;
}

export async function fetchStatus(): Promise<Status> {
  const status = await request<Status>("/api/status");
  return { ...status, received_at: Date.now() };
}

/** Where the track is at a given time. It keeps moving between two status updates. */
export function positionAt(status: Status, now: number): number {
  const moved = status.is_playing ? Math.max(0, now - status.received_at) : 0;
  return Math.min(status.position_ms + moved, status.track?.duration_ms ?? 0);
}

export function control(action: "play" | "pause" | "next" | "previous") {
  return request(`/api/control?action=${action}`, { method: "POST" });
}

export function setVolume(value: number) {
  return request(`/api/volume?value=${value}`, { method: "POST" });
}

export function play({ context_uri, uri }: Target) {
  return request("/api/play", {
    method: "POST",
    body: JSON.stringify({ context_uri, offset_uri: uri }),
  });
}

export function fetchPage<T>(path: string, offset?: Page<T>["next"]) {
  return request<Page<T>>(offset ? `${path}?offset=${offset}` : path);
}

export function search(query: string) {
  return request<SearchResult>(`/api/search?q=${encodeURIComponent(query)}`);
}
