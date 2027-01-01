import { addEventListener, callable, removeEventListener } from "@decky/api";
import { useEffect, useRef } from "react";

export interface Result {
  ok: boolean;
  error?: string;
}

export interface Engine {
  engine: "librespot" | "soloist";
  state: "off" | "starting" | "offline" | "installing" | "pairing" | "ready" | "refused" | "failed";
  error: string | null;
  device_name: string;
  soloist_ready: boolean;
}

export interface Track {
  name: string;
  artist: string;
  album: string;
  artwork_url: string | null;
}

export interface Settings {
  device_name: string;
  bitrate: number;
}

export interface Account {
  authenticated: boolean;
  needs_reauth: boolean;
}

export interface Device {
  id: string;
  name: string;
  is_active: boolean;
}

export interface PlaybackEvent {
  event: "playing" | "paused" | "stopped" | "volume_set";
  volume?: number;
}

interface Status {
  engine: Engine;
  settings: Settings;
  track: Track | null;
  volume: number | null;
  is_playing: boolean;
}

export const getStatus = callable<[], Status>("get_status");
export const getAccount = callable<[], Account>("get_auth_status");
export const logout = callable<[], Result>("logout_spotify");

export const startEngine = callable<[], Result>("start_engine");
export const stopEngine = callable<[], Result>("stop_engine");
export const switchEngine = callable<[Engine["engine"]], Result>("use_engine");
export const changeSetting = callable<[keyof Settings, string | number], Result & { settings?: Settings }>("set_setting");

export const startLogin = callable<[], Result & { landing_url?: string }>("start_oauth");
export const startSoloistSetup = callable<[], Result & { landing_url?: string }>("start_soloist_setup");
export const startPairing = callable<[], Result & { landing_url?: string }>("start_pairing");
export const cancelSetup = callable<[], Result>("cancel_setup");

export const controlPlayback = callable<["play" | "pause" | "next" | "previous"], Result>("control_playback");
export const changeVolume = callable<[number], Result>("set_volume");
export const getDevices = callable<[], Result & { devices?: Device[] }>("get_devices");
export const transferPlayback = callable<[string], Result>("transfer_playback");
export const getDashboardUrl = callable<[], Result & { url?: string }>("get_dashboard_url");

/** Calls the latest handler whenever the backend sends this event. */
export function useBackendEvent<T = void>(name: string, handler: (payload: T) => void) {
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => {
    const listener = addEventListener<[T]>(name, (payload) => latest.current(payload));
    return () => removeEventListener(name, listener);
  }, [name]);
}
