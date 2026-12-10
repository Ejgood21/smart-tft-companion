"""Check whether the public search pages can be opened inside the companion."""

from http.client import HTTPException
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from .live_data import NoRedirect

SEARCH_PAGES = {
    "academy": "https://tftacademy.com/tierlist/comps",
    "meta": "https://www.metatft.com",
}


def allows_framing(headers, origin: str) -> bool:
    parent = urlsplit(origin)
    allowed_sources = {"*", f"{parent.scheme}:", origin, f"{parent.scheme}://{parent.hostname}:*"}
    policies = [policy for header in headers.get_all("Content-Security-Policy", []) for policy in header.lower().split(",")]
    ancestors = []
    for policy in policies:
        for directive in policy.split(";"):
            name, *sources = directive.split() or ("",)
            if name == "frame-ancestors":
                ancestors.append(sources)
                break
    if ancestors:
        return all(allowed_sources.intersection(sources) for sources in ancestors)
    options = {value.strip().lower() for header in headers.get_all("X-Frame-Options", []) for value in header.split(",")}
    return not options.intersection({"deny", "sameorigin"})


def framing_status(site: str, origin: str) -> str:
    request = Request(SEARCH_PAGES[site], headers={"Accept": "text/html", "User-Agent": "SmartTFTCompanion/6"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=3) as response:
            return "allowed" if allows_framing(response.headers, origin) else "blocked"
    except (OSError, HTTPException):
        return "unavailable"
