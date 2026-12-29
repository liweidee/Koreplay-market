#!/usr/bin/env python3
"""Sync the JLPlay plugin market from the latest JLPlay (Koreplay fork) release.

The market only carries the plugins that are NOT preinstalled in the JLPlay
APK (seed: ui/media3/java/quickjs/python).  Every .koreplugin is bound to the
host's formal signing certificate and to the exact libmobile_guard.so hash of
the build that produced it, so market plugins must come from the same CI
build as the host APK.  This script therefore:

1. finds the newest published hjdhnx/Koreplay release (tag v<ver>-b<build>),
2. downloads the non-seed arm64 plugins and verifies each plugin.json
   (applicationId, formal signer, plugin id/version, shared guard hash),
3. publishes them as assets of a release in this market repository
   (tag plugins-<pluginVersion>), and
4. regenerates market/catalog.json (schemaVersion 1), keeping older plugin
   versions so hosts on an older build can still pick a compatible one.

Run by .github/workflows/sync-market.yml on a schedule, on manual dispatch,
and when the sync tooling itself changes.  GITHUB_TOKEN needs contents:write
on this repository only; the source repository is public.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

SOURCE_REPO = os.environ.get("SOURCE_REPO", "hjdhnx/Koreplay")
MARKET_REPO = os.environ.get("MARKET_REPO", "hjdhnx/JLPlay-market")
APPLICATION_ID = "com.hjdhnx.whalefall"
# SHA-256 of the JLPlay formal signing certificate (CN=WhaleFall).
FORMAL_SIGNER_SHA256 = "c557d9ec07d1543f8542f5faaa9d0c4238f8400b1ab058b4829a755123f296f6"
ABI = "arm64-v8a"
# Plugins that are not embedded as seed packages in the APK.
PLUGIN_IDS = ["ijk", "node", "zhuiju", "nodeprojects", "ssh", "webpages",
              "novel", "comic", "audio", "demo"]
# Display names/descriptions for capability plugins whose manifest has none.
DISPLAY = {
    "ijk": ("IJK 播放器", "IJK 播放引擎，未内置，按需安装。"),
    "node": ("Node.js 运行时", "Node.js 接口与项目运行支持，未内置，按需安装。"),
}


def api(method, path, token=None, body=None, upload=False):
    if path.startswith("https://"):
        url = path
    elif upload:
        url = f"https://uploads.github.com{path}"
    else:
        url = f"https://api.github.com{path}"
    data = None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "jlplay-market-sync",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if isinstance(body, (bytes, bytearray)):
        data = bytes(body)
        headers["Content-Type"] = "application/octet-stream"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"message": raw[:1000]}
        return error.code, parsed


def must(method, path, token=None, body=None, upload=False):
    status, result = api(method, path, token=token, body=body, upload=upload)
    if status >= 300:
        raise SystemExit(f"{method} {path} -> {status}: {json.dumps(result)[:1000]}")
    return result


def download(url, dest):
    request = urllib.request.Request(url, headers={"User-Agent": "jlplay-market-sync"})
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(request, timeout=300) as response, open(dest, "wb") as out:
        while True:
            chunk = response.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def latest_source_release(token, wanted_tag=None):
    releases = must("GET", f"/repos/{SOURCE_REPO}/releases?per_page=30", token=token)
    candidates = []
    for release in releases:
        if release.get("draft"):
            continue
        match = re.fullmatch(r"v(.+)-b(\d+)", release.get("tag_name", ""))
        if not match:
            continue
        if wanted_tag and release["tag_name"] != wanted_tag:
            continue
        assets = {a["name"]: a for a in release.get("assets", [])}
        if all(f"{pid}-{ABI}.koreplugin" in assets for pid in PLUGIN_IDS):
            candidates.append((int(match.group(2)), release, assets))
    if not candidates:
        raise SystemExit(f"no published {SOURCE_REPO} release with all market plugins found")
    candidates.sort(key=lambda item: item[0])
    return candidates[-1][1], candidates[-1][2]


def inspect_plugin(path, plugin_id):
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("plugin.json"))
    checks = {
        "pluginId": manifest.get("pluginId") == plugin_id,
        "applicationId": manifest.get("applicationId") == APPLICATION_ID,
        "signerSha256": manifest.get("signerSha256") == FORMAL_SIGNER_SHA256,
        "abis": manifest.get("abis") == [ABI],
        "pluginVersion": bool(re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,3}", manifest.get("pluginVersion", ""))),
        "guardSha256": bool(re.fullmatch(r"[0-9a-f]{64}", manifest.get("guardSha256", ""))),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise SystemExit(f"{path.name}: manifest check failed: {', '.join(failed)}")
    return manifest


def ensure_market_release(token, tag, title, notes, files):
    """Create the market release if needed and upload any missing assets."""
    status, release = api("GET", f"/repos/{MARKET_REPO}/releases/tags/{tag}", token=token)
    if status == 404:
        release = must("POST", f"/repos/{MARKET_REPO}/releases", token=token, body={
            "tag_name": tag,
            "name": title,
            "body": notes,
            "draft": False,
            "prerelease": False,
        })
        print(f"created release {tag}")
    elif status >= 300:
        raise SystemExit(f"GET release {tag} -> {status}: {json.dumps(release)[:500]}")
    existing = {a["name"]: a for a in release.get("assets", [])}
    for path in files:
        size = path.stat().st_size
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        asset = existing.get(path.name)
        if asset and asset.get("size") == size and asset.get("digest") == f"sha256:{sha}":
            print(f"asset ok {path.name}")
            continue
        if asset:
            must("DELETE", f"/repos/{MARKET_REPO}/releases/assets/{asset['id']}", token=token)
            print(f"replacing asset {path.name}")
        must("POST",
             f"/repos/{MARKET_REPO}/releases/{release['id']}/assets?name={path.name}",
             token=token, body=path.read_bytes(), upload=True)
        print(f"uploaded {path.name} ({size} bytes)")
    return release


def build_catalog(existing, plugins, source_release, market_tag):
    entries = {}
    extra_entries = []
    if existing:
        for entry in existing.get("entries", []):
            if entry.get("id") in PLUGIN_IDS and entry.get("kind") == "plugin":
                entries[entry["id"]] = entry
            elif entry.get("kind") != "plugin":
                # 非 koreplugin 条目（如 kind=vpm 的影视+模块）由人工维护，
                # 同步时原样保留，不被每日同步刷掉。
                extra_entries.append(entry)
    published_at = source_release.get("published_at") or ""
    for plugin in plugins:
        manifest = plugin["manifest"]
        pid = manifest["pluginId"]
        name, description = DISPLAY.get(
            pid, (manifest.get("title") or pid, manifest.get("description") or ""))
        entry = entries.setdefault(pid, {
            "id": pid, "name": name, "kind": "plugin",
            "description": description, "versions": [],
        })
        entry["name"] = name
        entry["description"] = description
        version = {
            "version": manifest["pluginVersion"],
            "abi": ABI,
            "url": (f"https://github.com/{MARKET_REPO}/releases/download/"
                    f"{market_tag}/{plugin['path'].name}"),
            "size": plugin["size"],
            "sha256": plugin["sha256"],
            "guardSha256": manifest["guardSha256"],
            "minSdk": 26,
            "minHostApi": manifest["compatibility"]["hostApiMin"],
            "maxHostApi": manifest["compatibility"]["hostApiMax"],
            "publishedAt": published_at,
            "notes": (f"与鲸落影视 JLPlay {source_release['tag_name']} 同批构建，"
                      "正式签名；需配套本体（guard 校验）。"),
        }
        entry["versions"] = [v for v in entry["versions"]
                             if not (v["version"] == version["version"] and v["abi"] == ABI)]
        entry["versions"].append(version)
        entry["versions"].sort(
            key=lambda v: [int(n) for n in v["version"].split(".")], reverse=True)
    ordered = [entries[pid] for pid in PLUGIN_IDS if pid in entries] + extra_entries
    return {
        "schemaVersion": 1,
        "name": "鲸落影视 JLPlay 插件市场",
        "description": ("鲸落影视（JLPlay）自有插件市场订阅源：未内置 koreplugin 插件与本体同批构建、"
                        "同一正式签名（仅适用于鲸落影视 arm64 版）；kind=vpm 条目为 VPM 模块"
                        "（自带签名，安装时走 VPM 验签与信任确认，不绑定 guard）。"),
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "entries": ordered,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default="market/catalog.json")
    parser.add_argument("--workdir", default="build/market-plugins")
    parser.add_argument("--source-tag", default=None,
                        help="sync a specific source release tag instead of the latest")
    parser.add_argument("--dry-run", action="store_true",
                        help="download and verify, generate catalog, but do not publish")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or None
    if not args.dry_run and not token:
        raise SystemExit("GITHUB_TOKEN is required to publish the market release")

    release, assets = latest_source_release(token, args.source_tag)
    print(f"source release {release['tag_name']} published {release.get('published_at')}")
    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    plugins = []
    for pid in PLUGIN_IDS:
        asset = assets[f"{pid}-{ABI}.koreplugin"]
        dest = workdir / asset["name"]
        size, sha = download(asset["browser_download_url"], dest)
        if size != asset["size"]:
            raise SystemExit(f"{asset['name']}: size {size} != asset size {asset['size']}")
        if asset.get("digest") and asset["digest"] != f"sha256:{sha}":
            raise SystemExit(f"{asset['name']}: sha256 does not match release asset digest")
        manifest = inspect_plugin(dest, pid)
        plugins.append({"path": dest, "size": size, "sha256": sha, "manifest": manifest})
        print(f"verified {asset['name']} v{manifest['pluginVersion']} sha256={sha[:12]}...")

    versions = {p["manifest"]["pluginVersion"] for p in plugins}
    guards = {p["manifest"]["guardSha256"] for p in plugins}
    if len(versions) != 1 or len(guards) != 1:
        raise SystemExit(f"plugins are not from one batch: versions={versions} guards={guards}")
    plugin_version = versions.pop()
    market_tag = f"plugins-{plugin_version}"

    sums = workdir / "SHA256SUMS.txt"
    sums.write_text("".join(f"{p['sha256']}  {p['path'].name}\n" for p in plugins))

    if args.dry_run:
        print(f"dry run: would publish release {market_tag} with "
              f"{len(plugins)} plugins + SHA256SUMS.txt")
    else:
        notes = (
            f"鲸落影视 JLPlay 未内置插件 {plugin_version}，与本体 "
            f"[{release['tag_name']}](https://github.com/{SOURCE_REPO}/releases/tag/{release['tag_name']}) "
            "同批构建、同一正式签名（guard 绑定配套本体）。\n\n"
            "订阅地址：`https://raw.githubusercontent.com/"
            f"{MARKET_REPO}/main/market/catalog.json`\n\n"
            "插件源自 Koreplay（AGPL-3.0），对应源码见 "
            f"https://github.com/{SOURCE_REPO}/tree/feat/arm64-seed-core 。非 Koreplay 官方市场。"
        )
        ensure_market_release(token, market_tag,
                              f"JLPlay 插件 {plugin_version}", notes,
                              [p["path"] for p in plugins] + [sums])

    catalog_path = Path(args.catalog)
    existing = None
    if catalog_path.is_file():
        try:
            existing = json.loads(catalog_path.read_text(encoding="utf-8"))
        except ValueError:
            existing = None
    catalog = build_catalog(existing, plugins, release, market_tag)
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {catalog_path} with {len(catalog['entries'])} entries")


if __name__ == "__main__":
    main()
