# GitHub Pages hosting and cutover

The GitHub Pages workflow builds `MyScoreBoard/wwwroot` as a static Blazor WebAssembly site. Pull requests and pushes to `main` only build candidate artifacts; they never deploy. GitHub Pages provides one live site per repository, so it cannot safely host an isolated staging copy alongside production. Validate the candidate on a separately provisioned staging host/site, then publish to this repository's Pages site only through the manually dispatched production job and its protected `github-pages` environment.

## Important hostname and local-data constraint

The current site metadata identifies `https://brave-forest-0ec434110.azurestaticapps.net/` as the public URL. That is an Azure-owned `azurestaticapps.net` hostname, not a domain controlled by this repository, so it cannot be attached to GitHub Pages or redirected with DNS. Keep Azure and that hostname online during validation and rollback. The exact hostname cannot be preserved on GitHub Pages; production cutover must wait until an account-controlled custom domain is selected and verified, or the GitHub Pages URL must be accepted as a new hostname. No Azure resource or DNS changes are made by this repository workflow.

Browser storage is origin-scoped (scheme, hostname, and port). IndexedDB database `myscoreboard`, its `games` and `active` stores, and localStorage preferences on the Azure hostname will not be visible on a `github.io` or custom-domain origin. A browser upgrade at the *same* origin retains existing data because the database schema and store names are unchanged. Moving to a different origin requires an explicit backup and import. The MAUI app uses its existing app-private `myscoreboard.db3` SQLite file; updating the installed app in place should retain that file, but it is not shared with browser storage.

### Transfer browser data to another origin

Before switching browser origins, open the old app at its existing HTTPS URL and run this one-time export in that origin's browser developer console. Save the downloaded JSON somewhere private; it contains local game history, active game data, and preferences.

```javascript
(async () => {
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open('myscoreboard');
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

Open the new site once so it creates the `myscoreboard` database, then run this import in the new origin. Select the saved backup. Import is intentionally refused if any IndexedDB store already contains data; do not use it to merge two databases.

```javascript
const picker = document.createElement('input');
picker.type = 'file';
picker.accept = 'application/json';
picker.onchange = async () => {
  const backup = JSON.parse(await picker.files[0].text());
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open('myscoreboard');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  const names = ['games', 'active', 'favoritegames', 'favoriteplayers']
    .filter(name => db.objectStoreNames.contains(name));
  const counts = await Promise.all(names.map(name => new Promise((resolve, reject) => {
    const request = db.transaction(name, 'readonly').objectStore(name).count();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  })));
  if (counts.some(count => count > 0) || Object.keys(backup.stores ?? {}).some(name => !names.includes(name))) {
    db.close();
    throw new Error('Target stores are not empty or the backup contains unsupported stores.');
  }
  await new Promise((resolve, reject) => {
    const tx = db.transaction(names, 'readwrite');
    for (const name of names) {
      for (const row of backup.stores[name] ?? []) tx.objectStore(name).put(row.value, row.key);
    }
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
  for (const [key, value] of Object.entries(backup.localStorage ?? {})) {
    if (value !== null) localStorage.setItem(key, value);
  }
  localStorage.setItem('hasActiveGame', backup.stores.active?.length ? 'true' : 'false');
  db.close();
  location.reload();
};
picker.click();
```

Keep the original browser data and backup until the new origin's history and active game have been checked. The app does not upload this backup anywhere. Native SQLite backups remain platform-specific and are not imported by the browser snippets.

## Configure Pages and validate staging

These are repository-owner actions; the workflow does not enable Pages or change repository settings.

1. Provision an independent staging host/site with its own origin; do not point the production domain or current Azure hostname at it. If staging content is sensitive, protect it with the staging host's access controls. The candidate artifact includes `noindex` metadata and a disallow-all `robots.txt`, but these are crawler hints, not password protection.
2. Push/merge the candidate to `main` or run **GitHub Pages → Run workflow** on `main` with `deploy_production` false. Download the `pages-candidate` artifact. For a root-hosted staging site, set `custom_domain` and `site_origin` to the staging origin on manual dispatch; for a project-path host, use its matching base path. This build is not deployed by this workflow.
3. Deploy the candidate artifact to the independent staging host using that host's deployment process. Verify the matching commit there before production. Check `/`, `/setup`, `/history`, and `/play` navigation and hard reloads on `/history` and `/setup`. Confirm Bootstrap/shared CSS, icons, manifest, and fonts load with no requests escaping the configured base path. Check PWA installation/update behavior and offline loading after the new service worker activates.
4. The build validates both `/<repository>/` (GitHub project site) and `/` (custom-domain root) outputs. `tools/prepare-pages.py` adjusts the base href, manifest scope/start URL, icons, published service-worker cache path, canonical metadata, sitemap, and `404.html` app-shell fallback. Do not copy a project-path artifact to a custom-domain root or vice versa.

The Pages preview is a different browser origin from the existing Azure site. It cannot see the Azure IndexedDB data unless you explicitly transfer a backup as described above.

## Domain verification and production approval

Create a `production` environment in **Settings → Environments**. Require at least one reviewer, enable prevention of self-review if available, and restrict deployments to `main`. The workflow waits for approval in this environment before deploying through the Pages-created `github-pages` environment. Without the `production` environment protection settings, the workflow has no reviewer gate.

For a domain you control:

1. Verify the domain in the GitHub account settings **before** pointing DNS to Pages. Add and retain the exact TXT record GitHub provides; do not use wildcard DNS records.
2. In **Settings → Pages**, add the verified custom domain. Confirm the domain is yours and set the correct URL as `site_origin` in the production workflow dispatch (for example `https://scores.example.com`).
3. For a subdomain, set its CNAME to `jamesmontemagno.github.io` (without a repository path). For an apex domain, use the A/AAAA or ALIAS/ANAME records currently shown in GitHub's Pages documentation and your Pages settings. Remove conflicting records only after reviewing their use. Validate DNS propagation and ownership before proceeding.
4. Wait for the certificate to be issued, then enable **Enforce HTTPS** in Pages settings. Keep the Azure deployment and any current records intact through the staging period.
5. After validating the matching staging commit, run **GitHub Pages → Run workflow** on `main`, set `deploy_production` and `staging_validated` to true, and set `custom_domain` and `site_origin` when publishing to a configured custom domain. A reviewer must approve the protected `production` environment before the deployment job runs. Pushes and pull requests never deploy to the production Pages site.
6. Smoke-test the production hostname, deep-link reloads, PWA install/update, active-game resume, history, and any imported backup. Do not delete the Azure app or its secrets as part of this migration.

The current Azure-generated URL cannot be used as `site_origin`: GitHub Pages cannot serve that hostname because its DNS zone is owned by Azure.

## Data-preservation acceptance checks

- On the existing browser origin, verify a paused game resumes and a completed game remains in history after the .NET 11 web build is published. The application keeps database version 8 and does not recreate or rename existing stores.
- On the existing installed MAUI app, create one paused game and one completed game, update the app in place, then verify both remain in `myscoreboard.db3`. The .NET 11 service keeps the current SQLite entity and JSON payload shape.
- On a new browser origin, import a backup and verify history, preferences, and any active game. Confirm the old origin still has its original data.
- For rematches, start from a completed history entry, cancel once and confirm no changes, then confirm a rematch. Verify same game/player names, fresh player IDs, round 1 with no prefilled scores (including for a prior zero-score game), and the unchanged original history record. Reload `/play` to verify the rematch resumes. If another game is active, confirm the rematch is refused and the existing active game remains unchanged.

## Rollback

Before cutover, rollback is simply to keep using the still-live Azure URL. After a custom-domain cutover, use the protected production workflow to publish a known-good `main` revision and, if necessary, restore the previous DNS target using the DNS provider's recorded values. DNS rollback may take the prior TTL to propagate. Retain the old Azure app, its configuration, and the previous browser-origin data until production and backup transfer have been verified.

References: [GitHub Pages custom-domain verification](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages), [GitHub Pages custom-domain DNS](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site), and [protected deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
