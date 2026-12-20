#!/usr/bin/env python3
import argparse
import base64
import hashlib
from html.parser import HTMLParser
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

OLD_HOST = "https://brave-forest-0ec434110.azurestaticapps.net"
REWRITTEN_ASSETS = {"index.html", "manifest.webmanifest", "robots.txt", "sitemap.xml"}


class AssetReferences(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"link", "script"}:
            self.urls.extend(value for name, value in attrs if name in {"href", "src"} and value)


def update_service_worker(site: Path, base_path: str) -> None:
    # Blazor generated integrity hashes before Pages rewrote the app shell.
    assets_path = site / "service-worker-assets.js"
    prefix = "self.assetsManifest = "
    contents = assets_path.read_text(encoding="utf-8").strip()
    manifest = json.loads(contents.removeprefix(prefix).removesuffix(";"))
    assets = manifest["assets"]
    if not REWRITTEN_ASSETS.issubset(asset["url"] for asset in assets):
        raise ValueError("Published service worker manifest is missing site metadata.")
    for asset in assets:
        path = (site / unquote(asset["url"])).resolve()
        if not path.is_relative_to(site.resolve()):
            raise ValueError("Service worker asset must be inside the published site.")
        digest = hashlib.sha256(path.read_bytes()).digest()
        integrity = "sha256-" + base64.b64encode(digest).decode("ascii")
        if asset["url"] in REWRITTEN_ASSETS:
            asset["hash"] = integrity
        elif asset["hash"] != integrity:
            raise ValueError(f"Published asset failed integrity check: {asset['url']}")

    version = hashlib.sha256(json.dumps(assets).encode("utf-8")).hexdigest()[:16]
    manifest["version"] = version
    assets_path.write_text(prefix + json.dumps(manifest, indent=2) + ";\n", encoding="utf-8")

    worker_path = site / "service-worker.js"
    worker = worker_path.read_text(encoding="utf-8")
    worker, count = re.subn(r'const base = "[^"]*";', f'const base = "{base_path}";', worker)
    if count != 1:
        raise ValueError("Expected exactly one base setting in published service-worker.js.")
    worker = re.sub(r"/\* Manifest version: .*? \*/", f"/* Manifest version: {version} */", worker)
    worker_path.write_text(worker, encoding="utf-8")

    for name in REWRITTEN_ASSETS | {worker_path.name, assets_path.name}:
        for suffix in (".br", ".gz"):
            (site / f"{name}{suffix}").unlink(missing_ok=True)


def prepare(site: Path, base_path: str, site_origin: str, noindex: bool) -> None:
    if not re.fullmatch(r"/(?:[A-Za-z0-9._~-]+/)*", base_path) or {".", ".."}.intersection(base_path.split("/")):
        raise ValueError("Base path must be / or a slash-delimited path without '.' or '..' segments.")
    parsed_origin = urlsplit(site_origin)
    if (
        parsed_origin.scheme != "https"
        or not parsed_origin.netloc
        or not re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?",
            parsed_origin.hostname or "",
        )
        or parsed_origin.netloc.lower() != (parsed_origin.hostname or "").lower()
        or parsed_origin.path not in {"", "/"}
        or parsed_origin.query
        or parsed_origin.fragment
        or parsed_origin.username
        or parsed_origin.password
        or site_origin not in {f"https://{parsed_origin.netloc}", f"https://{parsed_origin.netloc}/"}
    ):
        raise ValueError("Site origin must be an HTTPS origin without a path.")
    if not site.is_dir():
        raise FileNotFoundError(f"Static publish directory not found: {site}")

    public_root = f"{site_origin.rstrip('/')}{base_path.rstrip('/')}"
    for relative_path in ("index.html", "robots.txt", "sitemap.xml"):
        path = site / relative_path
        contents = path.read_text(encoding="utf-8")
        path.write_text(contents.replace(OLD_HOST, public_root), encoding="utf-8")

    index_path = site / "index.html"
    index = index_path.read_text(encoding="utf-8")
    index, count = re.subn(r'<base href="[^"]+"\s*/>', f'<base href="{base_path}" />', index)
    if count != 1:
        raise ValueError("Expected exactly one base href in published index.html.")
    if noindex:
        index, count = re.subn(
            r"</head>",
            '<meta name="robots" content="noindex, nofollow">\n</head>',
            index,
            count=1,
            flags=re.IGNORECASE,
        )
        if count != 1:
            raise ValueError("Expected exactly one closing head tag in published index.html.")
    index_path.write_text(index, encoding="utf-8")

    manifest_path = site / "manifest.webmanifest"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["start_url"] = base_path
    manifest["scope"] = base_path
    for icon in manifest["icons"]:
        icon["src"] = icon["src"].lstrip("/")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    (site / "404.html").write_text(index, encoding="utf-8")
    (site / ".nojekyll").touch()
    if noindex:
        (site / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    update_service_worker(site, base_path)
    verify(site, base_path, noindex)


def verify(site: Path, base_path: str, noindex: bool) -> None:
    index = (site / "index.html").read_text(encoding="utf-8")
    public_metadata = (
        index
        + (site / "robots.txt").read_text(encoding="utf-8")
        + (site / "sitemap.xml").read_text(encoding="utf-8")
    )
    if OLD_HOST in public_metadata:
        raise ValueError("Published metadata must not retain the old Azure hostname.")
    manifest = json.loads((site / "manifest.webmanifest").read_text(encoding="utf-8"))
    worker = (site / "service-worker.js").read_text(encoding="utf-8")
    if f'<base href="{base_path}" />' not in index:
        raise ValueError("Published index.html has an incorrect base href.")
    if noindex != ('<meta name="robots" content="noindex, nofollow">' in index):
        raise ValueError("Published index.html has an incorrect robots directive.")
    if noindex != ((site / "robots.txt").read_text(encoding="utf-8") == "User-agent: *\nDisallow: /\n"):
        raise ValueError("Published robots.txt has an incorrect crawler directive.")
    if manifest["start_url"] != base_path or manifest["scope"] != base_path:
        raise ValueError("Published manifest has an incorrect start URL or scope.")
    if any(icon["src"].startswith("/") for icon in manifest["icons"]):
        raise ValueError("Manifest icons must use base-relative URLs.")
    for icon in manifest["icons"]:
        if not (site / unquote(icon["src"])).is_file():
            raise FileNotFoundError(f"Manifest icon is missing: {site / icon['src']}")
    if f'const base = "{base_path}";' not in worker:
        raise ValueError("Published service worker has an incorrect base path.")
    if (site / "404.html").read_text(encoding="utf-8") != index:
        raise ValueError("404.html must be the configured app shell for deep-link reloads.")
    if not (site / ".nojekyll").is_file():
        raise ValueError("Pages output must include .nojekyll to preserve _framework assets.")
    references = AssetReferences()
    references.feed(index)
    for reference in references.urls:
        parsed = urlsplit(reference)
        if parsed.scheme or parsed.netloc or not parsed.path or parsed.path in {".", "./"}:
            continue
        if parsed.path.startswith("/"):
            raise ValueError(f"Static asset URL must be base-relative: {reference}")
        asset = site / unquote(parsed.path)
        if not asset.is_file():
            raise FileNotFoundError(f"Static asset referenced by index.html is missing: {asset}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Configure a Blazor publish directory for GitHub Pages.")
    parser.add_argument("site", type=Path, help="Published static wwwroot directory")
    parser.add_argument("base_path", help='Hosting path, e.g. "/" or "/blazor-scorekeeper/"')
    parser.add_argument("site_origin", help="HTTPS host origin without a path")
    parser.add_argument("--noindex", action="store_true", help="Prevent crawlers from indexing a staging build")
    args = parser.parse_args()
    prepare(args.site, args.base_path, args.site_origin, args.noindex)
