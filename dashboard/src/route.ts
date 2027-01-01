import { useSyncExternalStore } from "react";
import type { Tile } from "./api";

export type ListView = "playlists" | "liked" | "albums" | "artists" | "episodes";
export type TileKind = "playlist" | "album" | "artist";

export type Route =
  | { view: "library" | ListView }
  | { view: TileKind; tile: Tile }
  | { view: "search"; query: string };

const HOME: Route = { view: "library" };

function subscribe(onChange: () => void) {
  addEventListener("popstate", onChange);
  return () => removeEventListener("popstate", onChange);
}

/** The page being shown. It lives in the browser history, so Back works everywhere. */
export function useRoute(): Route {
  return useSyncExternalStore(subscribe, () => history.state ?? HOME);
}

export function navigate(route: Route, { replace = false } = {}) {
  if (replace) history.replaceState(route, "");
  else history.pushState(route, "");
  dispatchEvent(new PopStateEvent("popstate"));
  scrollTo(0, 0);
}
