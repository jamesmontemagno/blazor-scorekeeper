# GitHub Pages hosting and cutover

The GitHub Pages workflow packages the **published** Blazor WebAssembly `wwwroot`, not the source directory. Pull requests and pushes to `main` only build candidate artifacts; they never deploy. Pages serves one live site per repository. Validate a candidate on an independent staging host before requesting a manual deployment through the protected `production` environment and the Pages `github-pages` environment.

## Important hostname and local-data constraint

**First confirm the URL people actually use** against Azure's custom-domain bindings and an existing browser installation. Record the DNS targets, TTLs, HTTPS settings, current build and service-worker scope. If users already visit a domain you control, keep that exact HTTPS hostname, port and app path on Pages. Do not switch between apex and `www` or redirect users to `github.io` as a migration step.

The repository metadata names `https://brave-forest-0ec434110.azurestaticapps.net/`. Azure owns that hostname; it cannot be attached to Pages. If this is the public origin, **keep Azure live and stop the cutover** until the owner explicitly accepts a new origin and a transfer plan. A DNS change or redirect cannot transfer browser storage. Prefer a dedicated custom domain: project paths on `jamesmontemagno.github.io` share an origin with other projects on that host.

Browser storage is origin-scoped (scheme, hostname, and port). IndexedDB database `myscoreboard`, its `games` and `active` stores, and localStorage preferences on the Azure hostname will not be visible on a `github.io` or custom-domain origin. A browser upgrade at the *same* origin retains existing data because the database schema and store names are unchanged. Moving to a different origin requires an explicit backup and import. The MAUI app uses its existing app-private `myscoreboard.db3` SQLite file; updating the installed app in place should retain that file, but it is not shared with browser storage.

### Transfer browser data to another origin

Pause play and close other tabs. In each browser profile or installed app with data, open the old app at its existing HTTPS URL and run this one-time export in that origin's browser developer console. Save the downloaded JSON somewhere private; it contains local game history, active game data, and preferences. If developer tools aren't available, keep using the original origin until you have a verified transfer method.

```javascript
(async () => {
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open('myscoreboard');
    request.onupgradeneeded = () => request.transaction.abort();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  const backup = { version: db.version, stores: {}, localStorage: {} };
  for (const name of ['games', 'active', 'favoritegames', 'favoriteplayers']) {
    if (!db.objectStoreNames.contains(name)) continue;
    backup.stores[name] = await new Promise((resolve, reject) => {
      const rows = [];
      const request = db.transaction(name, 'readonly').objectStore(name).openCursor();
      request.onsuccess = () => {
        const cursor = request.result;
        if (cursor) {
          rows.push({ key: cursor.key, value: cursor.value });
          cursor.continue();
        } else resolve(rows);
      };
      request.onerror = () => reject(request.error);
    });
  }
  for (const key of ['hasActiveGame', 'lastGameName', 'lastPlayers', 'appTheme']) {
    backup.localStorage[key] = localStorage.getItem(key);
  }
  if (backup.stores.active?.length) backup.localStorage.hasActiveGame = 'true';
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(backup, null, 2)], { type: 'application/json' }));
  link.download = 'my-score-keeper-backup.json';
  link.click();
  URL.revokeObjectURL(link.href);
  db.close();
})();
```

Open the new site once so it creates the `myscoreboard` database. Run this import on the new origin and select **only your own backup**. It refuses to merge with populated stores and restores the saved setup and theme. Do not import real user data into staging.

```javascript
const picker = document.createElement('input');
picker.type = 'file';
picker.accept = 'application/json';
picker.onchange = async () => {
  const backup = JSON.parse(await picker.files[0].text());
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open('myscoreboard');
    request.onupgradeneeded = () => request.transaction.abort();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  const names = ['games', 'active', 'favoritegames', 'favoriteplayers'];
  if (backup.version > db.version || !Array.isArray(backup.stores?.games) ||
      !Array.isArray(backup.stores.active) ||
      Object.keys(backup.stores).some(name => !names.includes(name)) ||
      names.some(name => !db.objectStoreNames.contains(name)) ||
      backup.stores.active.some(row => row.key !== 'current')) {
    db.close();
    throw new Error('Incompatible database or backup.');
  }
  await new Promise((resolve, reject) => {
    const tx = db.transaction(names, 'readwrite');
    tx.oncomplete = resolve;
    tx.onabort = () => reject(tx.error ?? new Error('Target is not empty. Import cancelled.'));
    for (const name of names) {
      const store = tx.objectStore(name);
      const count = store.count();
      count.onsuccess = () => {
        if (count.result) return tx.abort();
        for (const row of backup.stores[name] ?? []) store.add(row.value, row.key);
      };
    }
  }).finally(() => db.close());
  for (const key of ['lastGameName', 'lastPlayers', 'appTheme']) {
    const value = backup.localStorage?.[key];
    if (typeof value === 'string') localStorage.setItem(key, value);
  }
  localStorage.setItem('hasActiveGame', backup.stores.active.length ? 'true' : 'false');
  location.reload();
};
picker.click();
```

Keep the original browser data and backup until the new origin's history and active game have been checked. The app does not upload this backup anywhere. Native SQLite backups remain platform-specific and are not imported by the browser snippets.

## Configure Pages and validate staging

These are repository-owner actions; the workflow does not enable Pages or change repository settings.

1. Provision an independent HTTPS staging host with password protection at the host or access proxy. Use a dedicated staging origin, not a path on production. Verify anonymous requests cannot fetch the app. The candidate's `noindex` metadata and disallow-all `robots.txt` are crawler hints, not access control.
2. Run **GitHub Pages → Run workflow** on `main` with `deploy_production` false and `staged_commit` blank. Enter the staging HTTPS origin in `site_origin`. Select `custom_domain` for a root site (`/`); leave it unchecked for `/blazor-scorekeeper/`. Download `pages-candidate`. Record the full commit SHA and base path in the run summary. A PR build is for inspection only, not a production candidate.
3. Serve the candidate unchanged on staging, including `_framework`, `_content`, `404.html` and `.nojekyll`. Configure missing routes to return `404.html` without changing the address. On Pages, a first visit to a deep link returns HTTP 404 with the app shell; verify that Blazor renders the requested page. Check Home, Setup, History, Settings and Play, including hard reloads. Check that Bootstrap, icons, fonts, manifest and framework assets load from the selected base path.
4. Check install, **Update now**, offline reload and the acceptance checks below with synthetic data. Record the staging URL, run, SHA and results for the reviewer. The workflow validates both base paths and refreshes service-worker hashes after rewriting metadata. Never edit the artifact in place or use a project-path artifact at a custom-domain root.

## Domain verification and production approval

Before any production dispatch, configure **Settings → Environments → production** with the repository owner's required approval, prevent self-review where supported, and restrict deployments to `main`. Have another maintainer dispatch if necessary. **Do not proceed without a working reviewer gate**: naming an environment alone does not require approval. In **Settings → Pages → Build and deployment → Source**, select **GitHub Actions**, not branch publishing. Limit the `github-pages` environment to `main` as well.

For a domain you control, complete steps 1–2 before dispatch. Skip them for an explicitly approved new project-site origin.

1. Verify the domain in the GitHub account settings **before** pointing DNS to Pages. Add and retain the exact TXT record GitHub provides; do not use wildcard DNS records.
2. In **Settings → Pages**, add the verified custom domain. Confirm the domain is yours and set the correct URL as `site_origin` in the production workflow dispatch (for example `https://scores.example.com`).
3. After staging passes, run **GitHub Pages → Run workflow** on `main`, set `deploy_production` true and paste the full staging SHA in `staged_commit`. For the default project site, leave `custom_domain` unchecked and `site_origin` empty. For a custom domain, check `custom_domain` and supply its production HTTPS origin. The workflow rebuilds that revision with production metadata, not the staging crawler restrictions. If `main` has advanced, validate a new candidate. The SHA check is an operator attestation, not a staging probe: the reviewer must compare the staging evidence, target and revision before approving `production`.
4. Only after approval and successful publication, coordinate any DNS change with the owner. For a subdomain, set its CNAME to `jamesmontemagno.github.io` (no repository path). For an apex use the current Pages A/AAAA or ALIAS/ANAME records. Check propagation and keep Azure's domain binding and previous DNS values available for rollback.
5. Verify certificate issuance and enable **Enforce HTTPS**. Plan for certificate provisioning time; roll back DNS if the existing hostname cannot serve HTTPS. Do not send users to an HTTP fallback.
6. Smoke-test the production hostname, deep-link reloads, PWA install/update, active-game resume, history, and any imported backup. Do not delete the Azure app or its secrets as part of this migration.

The current Azure-generated URL cannot be used as `site_origin`: GitHub Pages cannot serve that hostname because its DNS zone is owned by Azure.

## Data-preservation acceptance checks

- On the existing browser origin, verify a paused game resumes and a completed game remains in history after the .NET 11 web build is published. The application keeps database version 8 and does not recreate or rename existing stores.
- On the existing installed MAUI app, create one paused game and one completed game, update the app in place, then verify both remain in `myscoreboard.db3`. The .NET 11 service keeps the current SQLite entity and JSON payload shape.
- On a new browser origin, import a backup and verify history, preferences, and any active game. Confirm the old origin still has its original data.
- For rematches, start from a completed history entry, cancel once and confirm no changes, then confirm a rematch. Verify same game/player names, fresh player IDs, round 1 with no prefilled scores (including for a prior zero-score game), and the unchanged original history record. Reload `/play` to verify the rematch resumes. If another game is active, confirm the rematch is refused and the existing active game remains unchanged.

## Rollback

Before cutover, keep using Azure. If cutover fails, restore the saved DNS records to the still-bound Azure site, allow for the previous TTL, and recheck HTTPS, History and Resume. For a Pages-only rollback, revert the affected changes on `main`, stage that revision, then repeat the protected production dispatch. Close all app tabs and reopen to activate the restored worker. Do not clear site data. If users played on a different origin, back it up separately before switching back; the databases do not sync or merge automatically. Retain Azure, its configuration and secrets throughout rollback.

References: [GitHub Pages custom-domain verification](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages), [GitHub Pages custom-domain DNS](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site), and [protected deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
