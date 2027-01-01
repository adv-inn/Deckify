import { DialogButton, DropdownItem, Focusable, Navigation, PanelSectionRow, SliderField } from "@decky/ui";
import { useQuickAccessVisible } from "@decky/api";
import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { FaPause, FaPlay, FaSpotify, FaStepBackward, FaStepForward } from "react-icons/fa";
import {
  changeVolume,
  controlPlayback,
  getDashboardUrl,
  getDevices,
  getStatus,
  transferPlayback,
  useBackendEvent,
  type Device,
  type Engine,
  type PlaybackEvent,
  type Track,
} from "./backend";
import { ActionRow, DESCRIPTION, LABEL, run } from "./ui";

const oneLine: CSSProperties = { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" };
const twoLines: CSSProperties = {
  display: "-webkit-box",
  overflow: "hidden",
  WebkitBoxOrient: "vertical",
  WebkitLineClamp: 2,
};

function TrackCard({ track }: { track: Track }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "4px 0", color: LABEL }}>
      {track.artwork_url && <img src={track.artwork_url} width={72} height={72} style={{ borderRadius: 4 }} />}
      <div style={{ flex: 1, minWidth: 0, lineHeight: 1.3 }}>
        <div style={{ ...twoLines, fontWeight: 700 }}>{track.name}</div>
        <div style={{ ...oneLine, color: DESCRIPTION }}>{track.artist}</div>
      </div>
      <FaSpotify size={21} title="Spotify" style={{ flexShrink: 0, alignSelf: "flex-start" }} />
    </div>
  );
}

function ControlButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <DialogButton
      style={{ flex: 1, minWidth: 0, padding: "12px 0" }}
      onOKActionDescription={label}
      onClick={(event: MouseEvent) => {
        (event.currentTarget as HTMLElement).blur();
        onClick();
      }}
    >
      {children}
    </DialogButton>
  );
}

function Volume({ value }: { value: number }) {
  const [draft, setDraft] = useState<number | null>(null); // what the slider shows until Spotify has it
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const change = (next: number) => {
    setDraft(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      await run(changeVolume(next));
      setDraft((latest) => (latest === next ? null : latest));
    }, 300);
  };

  return <SliderField label="Volume" value={draft ?? value} min={0} max={100} step={1} showValue onChange={change} />;
}

function DevicePicker() {
  const isVisible = useQuickAccessVisible();
  const [devices, setDevices] = useState<Device[]>([]);

  const refresh = useCallback(async () => {
    const result = await getDevices();
    if (result.devices) setDevices(result.devices);
  }, []);

  useEffect(() => {
    if (!isVisible) return;
    refresh();
    const timer = setInterval(refresh, 30000);
    return () => clearInterval(timer);
  }, [isVisible, refresh]);
  useBackendEvent("device_changed", refresh);
  useBackendEvent<Engine>("engine_status", ({ state }) => {
    if (isVisible && state === "ready") setTimeout(refresh, 1000); // Spotify lists this device a moment later
  });

  return (
    <DropdownItem
      label="Play on"
      layout="below"
      rgOptions={devices.map(({ id, name }) => ({ data: id, label: name }))}
      selectedOption={devices.find((device) => device.is_active)?.id}
      strDefaultLabel={devices.length ? "Choose a device" : "No devices found"}
      onChange={async ({ data }) => {
        await run(transferPlayback(data));
        setTimeout(refresh, 1000); // Spotify needs a moment to move the music
      }}
    />
  );
}

async function openDashboard() {
  const result = await run(getDashboardUrl());
  if (result?.url) Navigation.NavigateToExternalWeb(result.url);
}

export function NowPlaying() {
  const [track, setTrack] = useState<Track | null>(null);
  const [isPlaying, setPlaying] = useState(false);
  const [volume, setVolume] = useState<number | null>(null);

  useEffect(() => {
    getStatus().then((status) => {
      setTrack(status.track);
      setPlaying(status.is_playing);
      setVolume(status.volume);
    });
  }, []);
  useBackendEvent<Track>("track_metadata", setTrack);
  useBackendEvent<PlaybackEvent>("playback_event", ({ event, volume: next }) => {
    if (event === "volume_set") setVolume(next!);
    else setPlaying(event === "playing");
  });

  return (
    <>
      {track && (
        <PanelSectionRow>
          <TrackCard track={track} />
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <Focusable style={{ display: "flex", gap: 8, padding: "8px 0" }} flow-children="right">
          <ControlButton label="Previous" onClick={() => run(controlPlayback("previous"))}>
            <FaStepBackward />
          </ControlButton>
          <ControlButton
            label={isPlaying ? "Pause" : "Play"}
            onClick={() => run(controlPlayback(isPlaying ? "pause" : "play"))}
          >
            {isPlaying ? <FaPause /> : <FaPlay />}
          </ControlButton>
          <ControlButton label="Next" onClick={() => run(controlPlayback("next"))}>
            <FaStepForward />
          </ControlButton>
        </Focusable>
      </PanelSectionRow>
      {volume !== null && (
        <PanelSectionRow>
          <Volume value={volume} />
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <DevicePicker />
      </PanelSectionRow>
      <ActionRow onClick={openDashboard}>Open dashboard</ActionRow>
    </>
  );
}
