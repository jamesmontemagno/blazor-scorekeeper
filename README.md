# MyScoreBoard

A modern, mobile-friendly board game scorekeeper. Built with .NET 11 Blazor WebAssembly and a touch of flair. Tracks players, rounds, totals, history, and lets you pause/resume games with persistent storage in the browser.

<img width="1070" height="745" alt="image" src="https://github.com/user-attachments/assets/d78d2606-6592-4c0e-b35b-63c0c3d41268" />


## ✨ Features

- Quick game setup with saved defaults (game name + players)
- Round-based scoring with fast +/- adjustments and negative scores
- Automatic totals and leader/tie indicators
- Resume active game from Home (auto-saved in background)
- End-game winner modal with confetti celebration
- Game history with players, scores, winners, and confirmed rematches
- Clean, high-contrast, glassy UI tuned for mobile

## 🧱 Tech Stack

- Blazor WebAssembly (.NET 11)
- Bootstrap 5 styling (with custom glass theme)
- IndexedDB for durable storage (custom JS interop)
- localStorage for quick flags and preferences
- .NET MAUI 11 Blazor Hybrid with sqlite-net-pcl for local persistence
- One .NET 11 Razor library (`MyScoreBoardShared`) for both hosts

## 🚀 Getting Started

### Prerequisites
- .NET 11 SDK
- For native builds, the corresponding MAUI workload and platform SDK. The web project can be built independently without MAUI.

### Run the app
```pwsh
# from repo root
cd MyScoreBoard
dotnet build
dotnet run
# the app will serve at http://localhost:5261
```

### Verify the builds
From the repository root, publish the web app and, with the Android SDK and `maui-android` workload installed, build the native app:

```sh
dotnet publish MyScoreBoard/MyScoreBoard.csproj -c Release
dotnet build MyScoreBoardMaui/MyScoreBoardMaui.csproj -f net11.0-android
```

`dotnet build MyScoreBoard.sln` builds the hosts together with one shared project. Apple targets require macOS and the Xcode version matching the .NET iOS workload. The iOS workflow pairs Xcode 27.2 with workload set `11.0.101.1`.

### Project structure
```
MyScoreBoard.sln
MyScoreBoard/
  App.razor
  Program.cs
  Services/           # IndexedDB and localStorage JS interop
  wwwroot/            # Web entry point, IndexedDB module and PWA assets
MyScoreBoardMaui/
  MauiProgram.cs
  Services/           # SQLite and Preferences
MyScoreBoardShared/
  Pages/
    Home.razor        # Landing page with Resume button when a game is active
    GameSetup.razor   # Create a new game and add players
    GamePlay.razor    # Round entry, totals, leader/tie markers, end game
    GameHistory.razor # History cards and Rematch
  Layout/
    MainLayout.razor  # Top navbar (mobile friendly)
  Components/
    Confetti.razor    # Celebration overlay
  Models/
    GameModels.cs     # Player, Round, GameSession, GameStoreEntry
  Services/
    GameService.cs    # Game state and persistence orchestration
  wwwroot/
    css/app.css
    js/confetti.js    # Confetti animation (canvas-based)
    lib/bootstrap/
```

## 💾 Data Persistence

Web (Blazor) persistence
- Active games are saved to the `active` store in IndexedDB (via `wwwroot/js/indexedDb.js`).
- Completed games are appended to the `games` store.
- A quick `hasActiveGame` boolean is mirrored in `localStorage` for snappy UI.
- The web `IndexedDbService` wraps JS interop and exposes async store helpers.

MAUI persistence
- MAUI platforms use `sqlite-net-pcl` and a sqlite-backed `IndexedDbService` implementation that persists `GameStoreEntry` records in a local database file (`myscoreboard.db3`).
- `ILocalStorageService` on MAUI is implemented with `Preferences` for quick flags.

Shared architecture
- Models (Player, Round, GameSession, GameStoreEntry) live in `MyScoreBoardShared/Models` so both apps share types.
- Service interfaces (`IGameService`, `IIndexedDbService`, `ILocalStorageService`) live in `MyScoreBoardShared/Services`.
- The Blazor app registers JS-backed services; the MAUI app registers platform-backed implementations; both consume the shared interfaces via DI.

## 🌐 Hosting

See the [GitHub Pages cutover guide](docs/github-pages-cutover.md) for staging, approval, backup, and rollback. Changing hosting providers at the same HTTPS origin preserves browser storage. Changing the origin requires an explicit backup and import.

## 🧭 Usage Tips

- Tap a player card to add a score (+/- quick buttons included)
- The Next Round button enables once all players have scored this round
- End Game to see the winner popup and confetti, then return Home
- History cards show top players and final scores; delete any entry as needed
- To replay a completed game, choose **History → Rematch → Start Rematch**. The game and player names carry over in order, but round 1 starts unscored. A saved zero counts as a score. The original stays in history, and an existing active game must be finished first.

## 🛠️ Troubleshooting

- "Resume" button not showing:
  - Home checks `localStorage` first, then verifies IndexedDB in the background
  - Check the browser profile and exact site origin before starting another game
- Stale web app after an update:
  - Choose **Update now** when prompted or close all app tabs and reopen the site. Do not clear site data: that deletes local games and preferences.
- Hamburger not opening on mobile:
  - We include `bootstrap.bundle.min.js` and use `navbar-dark` with white icon

## 🤝 Contributing

Issues and PRs are welcome! Keep changes focused and include a short description of the UX impact.

## 📄 License

MIT
