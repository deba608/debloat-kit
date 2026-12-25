# Browser redesign implementation plan

**Goal** Make device selection, setup and app review accessible on desktop and phones.
**Architecture** Reuse the existing local server, DOM rendering and event handlers. Serve illustrations from the static allowlist.
**Tech stack** HTML, CSS, JavaScript, Python and Playwright.

- [x] Update tests/browser_smoke.py for light startup, theme switching, responsive layout and explicit Android setup.
- [x] Update the shell, device picker and grouped lists in debloat/ui/static. Keep review, history and recovery behavior intact.
- [x] Run python -m unittest discover -s tests -t . and python -m tests.browser_smoke. Inspect desktop and mobile screenshots with fake devices.
- [x] Package a separate local Windows preview and run its offline self-test.
