import { createContext, useContext } from "react";
import type { Target } from "./api";

interface Playback {
  currentId?: string;
  /** The URI that was tapped and has not started yet. */
  pending?: string;
  start: (target: Target) => void;
}

export const PlaybackContext = createContext<Playback>({ start: () => {} });

export const usePlayback = () => useContext(PlaybackContext);
