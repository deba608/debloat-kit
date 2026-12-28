# Debloat Kit brand assets

The blue D stands for Debloat Kit. A mint minus sign cuts through its left edge to represent removing unwanted apps.

## Files

| File | Use |
| --- | --- |
| [`logo.svg`](logo.svg) | Primary stacked logo (icon above wordmark) for light backgrounds. Vector, transparent. |
| [`logo-dark.svg`](logo-dark.svg) | Stacked logo for dark backgrounds. Vector, transparent. |
| [`logo-mark.svg`](logo-mark.svg) | Icon-only mark, 256×256 viewBox. Vector, transparent. |
| [`logo.png`](logo.png) | 1600×767 PNG of `logo.svg`, transparent. |
| [`logo-dark.png`](logo-dark.png) | 1600×767 PNG of `logo-dark.svg`, transparent. |
| [`logo-mark.png`](logo-mark.png) | 512×512 PNG of the icon, transparent. |
| [`debloat-kit.ico`](debloat-kit.ico) | Windows app icon, 16 to 256 px, made from `logo-mark.png` with a small margin. `tools/build.ps1` uses it. |
| [`screenshot-apps.png`](screenshot-apps.png) | 1896×927 screenshot of the Apps page on a real Windows 11 PC, light theme. Used by the README and the website. |
| [`screenshot-block-ads.png`](screenshot-block-ads.png) | 1280×820 screenshot of Block ads, taken from the fake-device demo (`python -m tests.ui_demo`) in the light theme. Retake it when that page changes. |
| [`screenshot-phone-apps.png`](screenshot-phone-apps.png) | 780×1688 (390×844 at 2x) Apps review in the Android app, from `python -m tests.ui_demo --phone-app` in Chrome, light theme. Used by the Android guide. |
| [`screenshot-phone-restart.png`](screenshot-phone-restart.png) | 780×1688 restart question in the Android app, same demo. Used by the Android guide and the website. |
| [`social-preview.png`](social-preview.png) | 1280×640 GitHub social preview card. Upload it under repository **Settings > General > Social preview**. |

## Colors

| Token | Hex | Where |
| --- | --- | --- |
| Ink | `#0B1220` | "Debloat" wordmark on light backgrounds |
| Ink inverse | `#F8FAFC` | "Debloat" wordmark on dark backgrounds |
| Blue | `#408AFF` to `#204FE8` | D, from top left to bottom right |
| Mint | `#12CE99` | Minus sign |
| Kit gradient (light) | `#2E63F6` to `#0EA372` | "Kit" wordmark |
| Kit gradient (dark) | `#7DB6FF` to `#3DDC97` | "Kit" wordmark |

The app header and favicon use [a copy of the mark](../debloat/ui/static/logo-mark.svg). Keep it identical to `logo-mark.svg`.

## Type and construction

- **Wordmark:** Sora Bold (700), tracking −0.022em, converted to outlines so the SVGs render identically everywhere. Sora is licensed under the [SIL Open Font License 1.1](https://github.com/google/fonts/blob/main/ofl/sora/OFL.txt).
- **Icon** - The D is 240 units tall on a 256×256 grid. The 136×44 minus sign has rounded ends and 18 units of clearance above and below.
- **Lockup** - The icon sits centred above the wordmark and is sized to 190 units tall, about 2× the wordmark cap height, so it stands out as the hero mark. There are 32 units of clear space between the bottom of the icon and the top of the wordmark ink.

When using the logo to link to or describe the project, keep the icon and wordmark unaltered and leave clear space of at least half the icon height around the lockup.
