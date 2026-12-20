# PWA Notes

The development worker uses the network. Test offline behavior with a Release publish over HTTPS or localhost.

- `MyScoreBoard/wwwroot/manifest.webmanifest`
- `MyScoreBoard/wwwroot/service-worker.js` (development)
- `MyScoreBoard/wwwroot/service-worker.published.js` (production)
- Update prompt component: `MyScoreBoard/Components/PWAUpdater.razor` (+ `.razor.css`) with script `MyScoreBoard/wwwroot/js/pwaUpdater.js`

The [Pages workflow](docs/github-pages-cutover.md) runs `tools/prepare-pages.py` on the **published** `wwwroot`. It sets the base path, manifest, service worker, metadata and `404.html`, then updates the asset integrity hashes and cache version. Use a fresh publish directory for each target. Changing a hashed file afterward can prevent offline installation.

After the worker activates, reload once, go offline and reopen History or Play. Check the icons and scores. For an update, keep a controlled tab open while a newer build becomes available. Reload and choose **Update now**, or close all tabs and reopen the app. Verify the active game still resumes; never clear site data as an update step.
