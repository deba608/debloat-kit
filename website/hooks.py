"""MkDocs hooks for the Debloat Kit website.

- Puts the version from debloat/__init__.py into the templates, so download links follow releases.
- Serves the logos and screenshots from assets/ without copying them into docs/.
- Rewrites links that point outside docs/ (README, CONTRIBUTING, source files) to GitHub.
- Gives each guide a search description and writes robots.txt.
"""

import hashlib
import json
import posixpath
import re
from pathlib import Path

from mkdocs.structure.files import File

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/deba608/debloat-kit"
ASSETS = ("logo.svg", "logo-dark.svg", "logo-mark.svg", "social-preview.png",
          "screenshot-apps.png", "screenshot-block-ads.png", "screenshot-phone-apps.png",
          "screenshot-phone-restart.png")
SITE_FILES = ("site.css", "site.js")
DESCRIPTIONS = {
    "download.md": "Get Debloat Kit for Windows, Android, macOS or Linux. Install with Scoop, set up Android updates with Obtainium or install the Python CLI from PyPI.",
    "android.md": "Review and remove preinstalled Android apps without root using Shizuku or ADB. See what you can restore and how to keep History when updating.",
    "windows.md": "Download Debloat Kit or install with Scoop. Review Windows 10 and 11 apps, disable suggestions and check recovery options before making changes.",
    "guide.md": "How Debloat Kit works: app ratings, previews, backups and undo. See the safety rules that keep Android phones and Windows PCs recoverable.",
    "packaging.md": "Build the Debloat Kit Windows, macOS and Linux apps from source, run the tests and verify release checksums.",
    "changelog.md": "Debloat Kit release notes: new features, Android phone app updates, app catalog changes, bug fixes and version history.",
}
ROOT_RELATIVE = ("changelog.md",)
EXCLUDED = ("docs/superpowers/", "docs/validation-android-workflow.md")
LINK = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)")


def version():
    text = (ROOT / "debloat" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def on_config(config):
    config.extra["version"] = version()
    # The last desktop-only release has no APK download.
    config.extra["android_apk"] = tuple(map(int, config.extra["version"].split("."))) > (2, 0, 4)
    config.extra["repo"] = REPO
    config.extra["bloat"] = bloat_names()
    # GitHub Pages caches files for 10 minutes; a content hash in the URL makes browsers fetch new versions.
    config.extra["v"] = asset_version()
    config.extra_css = [f"assets/site.css?v={config.extra['v']}"]
    config.extra_javascript = [f"assets/site.js?v={config.extra['v']}"]
    return config


def asset_version():
    digest = hashlib.sha256()
    for path in [ROOT / "website" / name for name in SITE_FILES] + [ROOT / "assets" / name for name in ASSETS]:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


def bloat_names(limit=18):
    """Real 'safe' catalog entries, Android and Windows interleaved, for the landing page."""
    data = ROOT / "debloat" / "data"
    android = json.loads((data / "android_packages.json").read_text(encoding="utf-8"))["packages"]
    windows = json.loads((data / "windows_apps.json").read_text(encoding="utf-8"))["apps"]

    def pick(items):
        return [e["name"] for e in items if e.get("rating") == "safe"]

    names, brands = [], {}
    for pair in zip(pick(android), pick(windows)):
        for name in pair:
            brand = name.split()[0].lower()
            if name not in names and brands.get(brand, 0) < 2:
                brands[brand] = brands.get(brand, 0) + 1
                names.append(name)
    return names[:limit]


def on_files(files, config):
    for name in ASSETS:
        files.append(File.generated(config, f"assets/{name}", abs_src_path=str(ROOT / "assets" / name)))
    for name in SITE_FILES:
        files.append(File.generated(config, f"assets/{name}", abs_src_path=str(ROOT / "website" / name)))
    return files


def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri in DESCRIPTIONS:
        page.meta.setdefault("description", DESCRIPTIONS[page.file.src_uri])
    if page.file.src_uri == "changelog.md":
        markdown = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # CHANGELOG.md is included from the repo root, so its links are relative to the root.
    base = "" if page.file.src_uri in ROOT_RELATIVE else posixpath.join("docs", posixpath.dirname(page.file.src_uri))

    def outside(match):
        target = match.group(1)
        path, _, anchor = target.partition("#")
        if not path:
            return match.group(0)
        resolved = posixpath.normpath(posixpath.join(base, path))
        if resolved.startswith("docs/") and not resolved.startswith(EXCLUDED):
            if not base:
                here = posixpath.dirname(page.file.src_uri)
                local = posixpath.relpath(resolved[len("docs/"):], here or ".")
                return f"]({local}{'#' + anchor if anchor else ''})"
            return match.group(0)
        url = f"{REPO}/{'tree' if path.endswith('/') else 'blob'}/main/{resolved.rstrip('/')}"
        return f"]({url}{'#' + anchor if anchor else ''})"

    markdown = markdown.replace("{{ version }}", config.extra["version"])
    return LINK.sub(outside, markdown)


def on_post_build(config):
    site = Path(config["site_dir"])
    (site / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {config['site_url']}sitemap.xml\n", encoding="utf-8")
