"""Shared catalog vocabulary: safety ratings and removal profiles."""

RATINGS = ("safe", "advanced", "unsafe", "never")

PROFILES = {
    "safe": ("safe",),
    "advanced": ("safe", "advanced"),
}

RATING_ORDER = {rating: index for index, rating in enumerate(RATINGS + ("unknown",))}
