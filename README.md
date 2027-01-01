# CS2 Demo HUD

[![README на русском](https://img.shields.io/badge/README-%D0%BD%D0%B0%20%D1%80%D1%83%D1%81%D1%81%D0%BA%D0%BE%D0%BC-blue?style=for-the-badge)](README.ru.md) [![Download](https://img.shields.io/github/v/release/Friskes/cs2-demo-hud?label=download&style=for-the-badge)](https://github.com/Friskes/cs2-demo-hud/releases/latest)

An overlay for watching Counter-Strike 2 demos on Windows. It replaces the CS2 demo radar with its own, which shows both teams or only what the player really saw in the match, and adds the player's keys, mouse, speed and spray. A full-screen 2D map helps to break down a round, and the built-in library downloads your recent matches from Valve.

![Radar, speed graph, keys and mouse of the watched player over a CS2 demo on Mirage](docs/images/hud-en.jpg)

*Player names in the screenshots are placeholders.*

This is a modified version of [TruePOV](https://github.com/Kran2K/cs2-truepov) by Kran2K. Changed in December 2026: demo library and downloads, new radar layers and widgets, full-screen map, Russian interface.

## Features

### Radar

- Both teams, or only what the player's team could see in the match: `F7` switches. It starts with both teams, and CS2's X-ray outlines are on too. For an honest point of view press `F7` and turn off X-Ray in the settings.
- Where enemies are looking, blinded players with a timer, grenades in flight, HE blasts, flash pops, smokes and fire.
- Bomb timer, smooth movement. Rotation, zoom and a square or round shape in the settings.

### Widgets

- Keys: movement, walk, crouch, jump, weapon slots and mouse buttons.
- Mouse: the mouse path on a pad, or the crosshair path over the game with shots marked.
- Aim lines (a button next to `sv_showimpacts`, off by default): where the crosshair moved in every gunfight of the player you watch, from the turn to the enemy to the last shot. The line stays put in the game world while the player moves and shoots, and its tail melts away behind the crosshair; how fast and how thick is up to two sliders in the settings. Blue is a flick, yellow the correction, grey the recoil control in a spray, dots show where the bullets were aimed. The numbers under the button: how big and how long each flick was and whether it stopped short of the head or went past it.
- Scroll wheel: when it turns and, if the demo gives it away, which way. CS2 records actions rather than the wheel, so it is worked out from weapon scrolling and wheel jumps.
- Speed graph with the real spread of every shot and a millisecond scale: did the player stop before shooting, how far apart were the shots, how much speed did strafe jumps add?
- Ready ring around the crosshair while the item in hand can't be used yet: blue while it is drawn, orange while it reloads, a white mark when the ammo is already in.
- Spray: the ideal recoil pull for the weapon next to the player's (rifles, SMGs, M249, Negev, CZ75-Auto).
- Impacts: where the bullets hit the enemy, with spread restored from the demo.
- Utility damage, radio calls for grenades and the bomb, voice chat with Mute and Solo per player, next round countdown.
- Buttons for CS2's own server bullet marks (`sv_showimpacts`, on by default) and for the camera: first person, third person, free cam.
- Click an avatar in CS2's top bar to switch to that player. If they are dead, the demo jumps straight to their next round.
- Solid Crosshair: your own crosshair at full opacity during demos. Your settings come back in the menu and when the app or CS2 closes.

![Speed graph with shots, keys, mouse, spray and impacts of an AK-47 burst](docs/images/widgets-en.jpg)

![Aim lines of two kills: an AWP flick with a correction and an AK-47 flick followed by a spray](docs/images/aim-lines.jpg)

`F2` turns on Move HUD mode: drag widgets with the mouse, scroll to resize them. Widgets are switched on and off in the settings (`F8`); Spray and Impacts are off by default.

### Full-screen map

The button in the corner of the radar opens a 2D map of the round above the demo timeline: names, HP, weapons (CS2 icons or text), shot lines, equipment, money, score, kill feed, round timer, bomb plant and defuse progress. The mouse wheel zooms in at the cursor.

![Full-screen map of a Mirage round with both teams, grenades and the kill feed](docs/images/map-en.jpg)

### Demo library

- Match cards with map, mode, score, duration and both teams with Steam avatars. Your team is marked.
- Download all saves your matchmaking demos from Valve servers into CS2's `replays` folder. Sign in with a QR code in the Steam mobile app to see your whole match history. Without signing in, the app gets your last 8 matches from the running Steam client while CS2 is closed.
- Matches you haven't downloaded yet are shown in grey with a Download button.
- Open a `.dem` file with `CS2DemoHUD.exe` (Explorer: Open with) and playback starts right away.

![Launcher with the demo library and the scoreboard of the selected match](docs/images/library-en.png)

### Playback control (from TruePOV)

The demo remote in the settings window jumps between rounds and kills. Player Lock follows one player and skips to the next round after they die; `F1` locks onto the player the demo is showing right now.

The interface is in English and Russian.

## Getting started

You need Windows 10 or 11 and CS2 in Windowed or Fullscreen Windowed mode: the overlay can't draw over exclusive fullscreen.

1. Download the zip from [Releases](../../releases), unpack it anywhere and run `CS2DemoHUD.exe`.
2. Double-click a demo in the library, or drop a `.dem`, `.dem.zst` or `.zip` file onto the window and click Watch. The app starts CS2 and opens the demo by itself; until it is on screen, the Watch button is off and shows what is going on. If CS2 is already running without the app, close it first.

The library lists CS2's `replays` folder and your `Downloads` folder; add others with the Folders button.

| Key | Action |
| --- | --- |
| `F8` | Settings and demo remote |
| `F7` | Radar: both teams or only what the player saw |
| `F2` | Move HUD: move and resize widgets |
| `F1` | Lock onto the player the demo is showing |

Keys can be changed in the settings. The language follows Windows (Russian for Russian, Ukrainian and Belarusian systems) and can be switched in the launcher; it applies after a restart.

## How it works

The app doesn't read CS2's memory, inject code or modify game files. It parses the demo file itself, gets the playback position from CS2 through Game State Integration (an official Valve interface: the app adds `gamestate_integration_truepov.cfg` to CS2's `cfg` folder) and sends console commands through `-netconport` on 127.0.0.1:2121.

CS2 starts with `-insecure` by default, which turns VAC off for that launch. Keep it on: there is no reason to have VAC running while the app sends console commands and Black Behind Map turns on `sv_cheats` inside the demo. Close third-party anti-cheats such as FACEIT before you start.

Console settings the app changes during a demo are restored in the menu and on exit. If CS2 was closed in the middle of a demo, run `cl_drawhud_force_radar 0` in the console before your next match.

## Privacy

Settings, the demo index and avatars stay in the app folder (`*.json`, `cache\`). The app talks only to Steam (sign-in, match history, avatars), Valve replay servers (demo downloads) and GitHub (update check).

Steam sign-in goes through a QR code that you confirm in the Steam mobile app, so the app never sees your password. The sign-in token is saved to `cache\steam_session.bin`, encrypted with your Windows account (DPAPI). Delete that file to sign out.

## Running from source

Python 3.10 or newer:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Start.bat
```

Portable build into `dist\`:

```bat
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python tools\build_portable.py
```

With the [.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/10.0) installed, the build also compiles `tools\c4_extractor.exe`, which tells the radar who sees the bomb on the ground. Without it, a CT's radar with enemies hidden (`F7`) never shows a dropped or planted bomb. Pushing a `v*` tag makes GitHub Actions build the zip and publish a release.

## License

[GPL-3.0](LICENSE), same as TruePOV. Demos are parsed with [demoparser2](https://github.com/LaihoE/demoparser) and [DemoFile.Net](https://github.com/saul/demofile-net). Map images come from CS2; weapon icons are taken from your local CS2 install. Not affiliated with Valve.
