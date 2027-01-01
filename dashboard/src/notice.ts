import type { Status } from "./api";

/** What keeps this device from playing music, and what to do about it. */
export function noticeFor({ engine }: Status): string | null {
  switch (engine.state) {
    case "off":
      return "Spotify Connect is off. Turn it on in the Deckify panel to play music on this device.";
    case "offline":
      return "Waiting for an internet connection.";
    case "installing":
      return "Installing Soloist. This can take a minute.";
    case "pairing":
      return engine.engine === "soloist"
        ? `One step left: open Spotify on your phone on the same Wi-Fi, play something, tap the devices button and choose ${engine.device_name}.`
        : "This device is not connected to Spotify yet. Choose Connect this device in the Deckify panel.";
    case "refused":
      return "Spotify does not send this account's music to librespot. Set up Soloist in the Deckify panel to get sound.";
    case "failed":
      return `${engine.error}. Turn Spotify Connect off and on in the Deckify panel to try again.`;
    default:
      return null;
  }
}
