<p align="center">
  <img src="assets/logo.png" width="128" alt="Deckify Logo">
</p>

<h1 align="center">Deckify</h1>

<p align="center">A Spotify music manager for Steam Deck, built as a <a href="https://github.com/SteamDeckHomebrew/decky-loader">Decky Loader</a> plugin.</p>

<p align="center">English | <a href="README_ZH.md">中文</a> | <a href="README_JP.md">日本語</a></p>

## Features

- **Spotify Connect** — Steam Deck appears as a Spotify Connect device, played by [librespot](https://github.com/librespot-org/librespot) or Spotify's own [Soloist](https://developer.spotify.com/documentation/soloist)
- **Playback Controls** — Play/pause, skip, previous, volume from the Quick Access panel
- **Device Management** — View and transfer playback between Spotify Connect devices
- **Custom Device Name** — Set the Spotify Connect display name or use the system hostname
- **Web Dashboard** — The current song, your whole library and Spotify search on one screen in the Steam browser
- **OAuth (PKCE)** — Secure Spotify login via QR code, no server required

## Screenshots

| Quick Access Panel | Playback Controls |
|:--:|:--:|
| ![Plugin Panel](assets/deckyInit.jpg) | ![Now Playing](assets/deckypanel.jpg) |

| QR Code Login | Dashboard Library |
|:--:|:--:|
| ![QR Login](assets/deckyQRcode.jpg) | ![Library](assets/dashboard-library.jpg) |

| Web Dashboard |
|:--:|
| ![Dashboard](assets/dashboard.jpg) |

## Install / Update

Requires [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) installed on your Steam Deck.

```bash
curl -fsSL https://deckify.advinn.co/install.sh | sh
```

The same command updates an existing installation to the [latest published release](https://github.com/adv-inn/Deckify/releases/latest), preserving settings and saved login data.

## Uninstall

Remove the plugin while keeping its settings and data for reinstallation:

```bash
curl -fsSL https://deckify.advinn.co/uninstall.sh | sh
```

To also delete saved login credentials, settings, cache, certificates, and logs (including legacy locations), explicitly opt into data removal:

```bash
curl -fsSL https://deckify.advinn.co/uninstall.sh | sh -s -- --purge
```

`--purge` can also clean up local Deckify data after the plugin has been removed. Both uninstall modes briefly stop and restart Decky Loader.

## No Sound or Skipping Songs

Spotify refuses to send music to librespot for a growing number of accounts. Songs then stay silent or skip one after another, and no librespot update or setting helps. Deckify stops the skipping, tells you about it, and can play through Soloist, Spotify's own player, instead:

1. Select **Set up Soloist** below the message in Deckify, or choose **Soloist** under **This device → Player** at any time. Then scan the QR code.
2. Follow the link on your phone to generate a Soloist API key, which requires Spotify Premium. Paste it on the page and save it. The key is for you only and stays on your Deck.
3. Deckify now downloads Soloist from Spotify. When it says that one step is left, open the Spotify app on the same Wi-Fi, play something, tap the devices button and choose your Deck.

Each Soloist build works for 90 days, and Deckify downloads the next one by itself. To go back, choose **librespot** under **Player**.

## Device Name

In Deckify's **This device → Device name**, enter a custom Spotify Connect name and select **Save device name**. If Spotify Connect is on, select **Restart Spotify Connect** to apply it. Leave the field empty and save to use the system hostname.

## Spotify Account Setup

Each user must register a Spotify App at [developer.spotify.com](https://developer.spotify.com):

1. Create a new app with the following settings:
   - **App name:** `Deckify`
   - **App description:** `Deckify`
   - **Redirect URI:** Select **Connect Spotify** in Deckify, scan the QR code and copy the exact URI shown there (for a lowercase `steamdeck` hostname: `https://steamdeck.local:39281/callback`)
   - Check **Web API**

   ![Create App](assets/createApp.png)

2. Copy the **Client ID** and paste it on the same page
3. When scanning the QR code, your browser may show a certificate security warning — this is expected (self-signed cert for local HTTPS). Proceed to continue.
4. The redirect URI must match exactly, including hostname capitalization. Use the URI shown on the login page even if you did not change your hostname.
5. On the last page, select **Connect your Deck** and allow it. Your Deck can then play music and appears in Spotify's device list. To do this later, select **Connect this device** in Deckify and scan the QR code. Your phone can use any network for this step.

## Development

### Prerequisites

- Node.js 20.19+ on the 20.x line (matching CI), 22.13+ on the 22.x line, or 24+
- pnpm v9
- Python 3.11+ to run the backend tests

### Build

```bash
pnpm i
pnpm run build    # builds plugin frontend + dashboard
```

### Checks

```bash
python -m unittest discover -s tests -v
pnpm run typecheck
pnpm run lint
```

The uninstall tests mock privileged commands; they do not remove the installed plugin or its data.

### Deploy to Steam Deck

```bash
./deploy.sh               # uses .vscode/settings.json defaults
./deploy.sh --build        # build before deploying
./deploy.sh deck@10.0.0.5  # override target
```

## Acknowledgments

- [librespot](https://github.com/librespot-org/librespot) (MIT) — Open source Spotify client library
- [Archivo](https://github.com/Omnibus-Type/Archivo) (OFL-1.1) — Dashboard typeface
- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) — Plugin framework for Steam Deck
- [@decky/ui](https://github.com/SteamDeckHomebrew/decky-frontend-lib) — Steam-native React components

## License

GPL-3.0
