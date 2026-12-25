"""How reliably a removed app can be brought back."""

from __future__ import annotations

AUTOMATIC = "automatic"
MANUAL = "manual"
UNCERTAIN = "uncertain"

LABELS = {
    AUTOMATIC: "automatic restore available",
    MANUAL: "manual reinstall from the Microsoft Store",
    UNCERTAIN: "may not be restorable",
}
