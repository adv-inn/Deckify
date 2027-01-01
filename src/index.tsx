import { PanelSection, staticClasses } from "@decky/ui";
import { definePlugin } from "@decky/api";
import { useCallback, useEffect, useState } from "react";
import {
  cancelSetup,
  getAccount,
  getStatus,
  logout,
  startLogin,
  startSoloistSetup,
  useBackendEvent,
  type Account,
  type Engine,
  type Settings,
} from "./backend";
import { EngineNotice, EngineSection } from "./EngineSection";
import { NowPlaying } from "./NowPlaying";
import { PhoneSetup, type Setup } from "./PhoneSetup";
import { ActionRow, deckifyIcon, notify, run, TextRow } from "./ui";

function Content() {
  const [engine, setEngine] = useState<Engine | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [account, setAccount] = useState<Account | null>(null);
  const [setup, setSetup] = useState<Setup | null>(null);

  const refreshAccount = useCallback(() => getAccount().then(setAccount), []);

  useEffect(() => {
    getStatus().then((status) => {
      setEngine(status.engine);
      setSettings(status.settings);
    });
    refreshAccount();
  }, [refreshAccount]);

  useBackendEvent<Engine>("engine_status", (next) => {
    setEngine(next);
    if (next.state === "installing") setSetup(null); // the key arrived from the phone
  });
  useBackendEvent("oauth_complete", () => {
    setSetup(null);
    refreshAccount();
    notify("Spotify is connected");
  });
  useBackendEvent("auth_expired", () => {
    refreshAccount();
    notify("Spotify signed you out. Connect your account again.");
  });

  const openSetup = async (title: string, start: typeof startLogin) => {
    const result = await run(start());
    if (result?.landing_url) setSetup({ title, url: result.landing_url });
  };
  const connect = () => openSetup("Connect Spotify", startLogin);
  const setUpSoloist = () => openSetup("Set up Soloist", startSoloistSetup);

  if (setup) {
    const cancel = () => {
      setSetup(null);
      run(cancelSetup());
    };
    return <PhoneSetup setup={setup} onCancel={cancel} />;
  }
  if (!engine || !settings || !account) return null;

  const { authenticated, needs_reauth: needsReauth } = account;
  return (
    <>
      <PanelSection>
        <EngineNotice engine={engine} onSetUpSoloist={setUpSoloist} />
        {!authenticated && (
          <>
            <TextRow title="Connect your Spotify account">Control your music and browse your library from here.</TextRow>
            <ActionRow onClick={connect}>Connect Spotify</ActionRow>
          </>
        )}
        {needsReauth && (
          <>
            <TextRow title="Reconnect your Spotify account">Deckify needs new permissions for its latest features.</TextRow>
            <ActionRow onClick={connect}>Reconnect Spotify</ActionRow>
          </>
        )}
        {authenticated && <NowPlaying />}
      </PanelSection>
      <EngineSection engine={engine} initialSettings={settings} onSetUpSoloist={setUpSoloist} />
      {authenticated && (
        <PanelSection title="Spotify account">
          <ActionRow onClick={() => run(logout()).then(refreshAccount)}>Disconnect Spotify</ActionRow>
        </PanelSection>
      )}
    </>
  );
}

export default definePlugin(() => ({
  name: "Deckify",
  titleView: <div className={staticClasses.Title}>Deckify</div>,
  content: <Content />,
  icon: deckifyIcon,
  // Steam hides the panel while a dropdown is open. Decky would unmount it then,
  // and whatever the choice leads to would be lost.
  alwaysRender: true,
}));
