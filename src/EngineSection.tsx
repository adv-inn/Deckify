import { DropdownItem, Field, PanelSection, PanelSectionRow, TextField, ToggleField } from "@decky/ui";
import { useState } from "react";
import {
  changeSetting,
  startEngine,
  stopEngine,
  switchEngine,
  type Engine,
  type Settings,
} from "./backend";
import { ActionRow, run, TextRow } from "./ui";

const PLAYERS = [
  { data: "librespot", label: "librespot" },
  { data: "soloist", label: "Soloist" },
];
const BITRATES = [96, 160, 320].map((data) => ({ data, label: `${data} kbps` }));

interface EngineProps {
  engine: Engine;
  onSetUpSoloist: () => void;
}

interface EngineNoticeProps extends EngineProps {
  onPair: () => void;
}

/** What keeps this device from playing music, with the way out of it. */
export function EngineNotice({ engine, onSetUpSoloist, onPair }: EngineNoticeProps) {
  const name = engine.device_name;
  switch (engine.state) {
    case "offline":
      return <TextRow title="No internet connection">Music can play here again once you are online.</TextRow>;
    case "installing":
      return <TextRow title="Installing Soloist">This can take a minute. You can close this menu.</TextRow>;
    case "pairing":
      return engine.engine === "soloist" ? (
        <TextRow title="One step left">
          Open Spotify on your phone on the same Wi-Fi, play something, tap the devices button and choose {name}. If
          that does not work, replace the Soloist key below.
        </TextRow>
      ) : (
        <>
          <TextRow title="Play your music on this device">
            Allow it once on your phone. Spotify then lists this device as {name}.
          </TextRow>
          <ActionRow onClick={onPair}>Connect this device</ActionRow>
        </>
      );
    case "refused":
      return (
        <>
          <TextRow title="No sound from librespot">
            Spotify does not send this account's music to librespot. Soloist, Spotify's own player, still works. Setting
            it up needs a Premium account.
          </TextRow>
          {engine.soloist_ready ? (
            <ActionRow onClick={() => run(switchEngine("soloist"))}>Use Soloist</ActionRow>
          ) : (
            <ActionRow onClick={onSetUpSoloist}>Set up Soloist</ActionRow>
          )}
        </>
      );
    case "failed":
      return (
        <>
          <TextRow title="This device cannot play music">{engine.error}</TextRow>
          <ActionRow onClick={() => run(startEngine())}>Try again</ActionRow>
        </>
      );
    default:
      return null;
  }
}

function describe({ state, device_name }: Engine): string {
  if (state === "off") return "Off";
  if (state === "starting") return "Starting";
  return state === "ready" ? `Ready as ${device_name}` : "Not ready";
}

function DeviceName({ saved, onSave }: { saved: string; onSave: (name: string) => void }) {
  const [name, setName] = useState(saved);
  return (
    <>
      <PanelSectionRow>
        <Field
          label="Device name"
          description="Shown in Spotify. Leave empty to use the system name."
          childrenLayout="below"
          childrenContainerWidth="max"
        >
          <TextField aria-label="Device name" value={name} onChange={(event) => setName(event.target.value)} />
        </Field>
      </PanelSectionRow>
      {name.trim() !== saved && <ActionRow onClick={() => onSave(name)}>Save device name</ActionRow>}
    </>
  );
}

interface EngineSectionProps extends EngineProps {
  initialSettings: Settings;
}

export function EngineSection({ engine, initialSettings, onSetUpSoloist }: EngineSectionProps) {
  const [settings, setSettings] = useState(initialSettings);
  const [needsRestart, setNeedsRestart] = useState(false);
  const isOn = engine.state !== "off";

  const save = async (key: keyof Settings, value: string | number) => {
    const result = await run(changeSetting(key, value));
    if (!result?.settings) return;
    setSettings(result.settings);
    setNeedsRestart(isOn);
  };

  const restart = async () => {
    setNeedsRestart(false);
    await run(stopEngine());
    await run(startEngine());
  };

  const choosePlayer = (player: Engine["engine"]) => {
    if (player === engine.engine) return;
    if (player === "soloist" && !engine.soloist_ready) onSetUpSoloist();
    else run(switchEngine(player));
  };

  return (
    <PanelSection title="This device">
      <PanelSectionRow>
        <ToggleField
          label="Spotify Connect"
          description={describe(engine)}
          checked={isOn}
          disabled={engine.state === "installing"}
          onChange={(on) => run(on ? startEngine() : stopEngine())}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <DropdownItem
          label="Player"
          rgOptions={PLAYERS}
          selectedOption={engine.engine}
          disabled={engine.state === "installing"}
          onChange={({ data }) => choosePlayer(data)}
        />
      </PanelSectionRow>
      {engine.engine === "soloist" ? (
        <ActionRow onClick={onSetUpSoloist}>Replace Soloist key</ActionRow>
      ) : (
        <PanelSectionRow>
          <DropdownItem
            label="Audio quality"
            rgOptions={BITRATES}
            selectedOption={settings.bitrate}
            onChange={({ data }) => save("bitrate", data)}
          />
        </PanelSectionRow>
      )}
      <DeviceName key={settings.device_name} saved={settings.device_name} onSave={(name) => save("device_name", name)} />
      {needsRestart && (
        <ActionRow description="Your change applies after a restart. Music on this device stops." onClick={restart}>
          Restart Spotify Connect
        </ActionRow>
      )}
    </PanelSection>
  );
}
