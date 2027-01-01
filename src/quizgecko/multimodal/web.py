"""Read one web address: an ordinary page, or a file the link points at.

Tavily reads pages, not files. extract() answers with raw_content, a string,
so it can never hand a model a picture, a recording or a video. A link that
points straight at a file is therefore downloaded and given to the readers
that already know those formats, which is the only way a .mp4 URL is read as
video rather than as whatever text happens to surround it.
"""

import ipaddress
import logging
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx
from tavily import TavilyClient

from quizgecko.core.config import settings
from quizgecko.multimodal.structured import ExtractedContent

logger = logging.getLogger(__name__)

# Long enough for a slow server to start sending, not so long that a dead host
# holds a worker. The read timeout covers each block, not the whole download,
# so a large file is not cut off merely for being large.
FETCH_TIMEOUT = httpx.Timeout(15.0, read=60.0)


def file_suffix(url: str) -> str:
    """The extension the link points at, lowercased, or "" for an ordinary page.

    The caller decides whether that extension is one we can read: this only
    says what the link ends in.
    """
    # The query string is not part of the name, so .../lecture.mp4?token=x is
    # still .mp4, and a percent-encoded path is decoded before it is read.
    return Path(unquote(urlparse(url).path)).suffix.lower()


def check_url(url: str) -> None:
    """Refuse anything but a public http(s) address.

    The server fetches whatever address a caller sends, so without this the
    endpoint would read this machine's own services and anything else on the
    network it sits in. A name is not resolved here, so this stops the plain
    cases, not a name that resolves inward later.
    """
    parts = urlparse(url)
    if parts.scheme not in ("http", "https"):
        raise ValueError("Only http and https links can be read.")

    host = (parts.hostname or "").lower()
    if not host:
        raise ValueError("That link has no host.")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("That link points at this machine.")

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return  # a name, not a literal address

    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
    ):
        raise ValueError("That link points inside this network.")


def download_file(url: str, folder: Path) -> Path:
    """Save what the link points at into `folder` and answer with its path.

    The file is read in blocks and abandoned the moment it passes the upload
    cap, so a multi-gigabyte video costs one refused request rather than a
    finished download that is then thrown away.
    """
    check_url(url)

    limit = settings.max_upload_mb * 1024 * 1024
    # The name matters for its suffix: read_file() picks its reader from the
    # extension, so a link with no name at all could not be read anyway.
    name = Path(unquote(urlparse(url).path)).name or "download"
    path = folder / name
    written = 0

    logger.info("Downloading %s", url)
    try:
        with httpx.stream(
            "GET", url, follow_redirects=True, timeout=FETCH_TIMEOUT
        ) as response:
            response.raise_for_status()
            with path.open("wb") as file:
                for block in response.iter_bytes():
                    written += len(block)
                    if written > limit:
                        raise ValueError(
                            f"That file is over {settings.max_upload_mb} MB. "
                            "Download it and upload the file instead."
                        )
                    file.write(block)
    except httpx.HTTPStatusError as error:
        raise ValueError(
            f"That link answered {error.response.status_code}."
        ) from error
    except httpx.HTTPError as error:
        # A refused connection, a DNS failure or a timeout. The caller chose
        # this address, so the reason belongs in the answer.
        raise ValueError(f"Could not fetch that link: {error}") from error

    if not written:
        raise ValueError("That link returned an empty file.")

    logger.info("Downloaded %d bytes as %s", written, name)
    return path


def read_url(url: str) -> ExtractedContent:
    """The text of one ordinary web page. The link stands in for a filename."""
    check_url(url)
    if not settings.tavily_api_key:
        raise ValueError("Reading web pages is off: TAVILY_API_KEY is not set.")

    logger.info("Asking Tavily to extract %s", url)
    client = TavilyClient(api_key=settings.tavily_api_key)
    response = client.extract(url, format="markdown")

    pages = response.get("results") or []
    text = (pages[0].get("raw_content") or "").strip() if pages else ""
    if not text:
        # A page Tavily could not read is reported in failed_results, with the
        # reason. An empty results list and no failure means a blank page.
        failed = response.get("failed_results") or []
        reason = (failed[0].get("error") if failed else None) or (
            "it has no readable text"
        )
        raise ValueError(f"Could not read that page: {reason}")

    if len(text) > settings.max_web_chars:
        logger.info("The page is long: keeping %d characters", settings.max_web_chars)
        text = text[: settings.max_web_chars]

    return ExtractedContent(
        source_type="web",
        # extract() answers with url, raw_content and images, and no title, so
        # the link is the best name there is.
        title=url,
        content=text,
        metadata={"filename": url, "extraction_method": "tavily"},
    )
