"""“Chrome on Android”: enough for someone to recognise their own device."""

# The first match wins. Browsers name each other: Edge also says Chrome, and Chrome says Safari.
_SYSTEMS = (
    ("Android", "Android"),
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Windows", "Windows"),
    ("CrOS", "Chromebook"),
    ("Mac OS X", "Mac"),
    ("Linux", "Linux"),
)
_BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser", "Samsung Internet"),
    ("Firefox", "Firefox"),
    ("FxiOS", "Firefox"),
    ("CriOS", "Chrome"),
    ("Chrome", "Chrome"),
    ("Safari", "Safari"),
)


def describe(user_agent: str | None) -> str:
    text = user_agent or ""
    system = next((name for sign, name in _SYSTEMS if sign in text), None)
    browser = next((name for sign, name in _BROWSERS if sign in text), None)
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "Unknown device"
