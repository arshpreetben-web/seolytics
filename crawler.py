
import time
import socket
import ipaddress
import requests

from collections import deque
from urllib.parse import urlparse, urljoin, urldefrag, urlunparse
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree
from bs4 import BeautifulSoup


# --------------------------------------------------
# URL VALIDATION AND NORMALIZATION
# --------------------------------------------------

def is_public_url(url):
    """Allow only HTTP/HTTPS URLs pointing to public IP addresses."""

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        hostname = parsed.hostname

        # Reject localhost and local machine names.
        if hostname.lower() == "localhost":
            return False

        # Resolve hostname and reject private or reserved IPs.
        addresses = socket.getaddrinfo(
            hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM
        )

        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])

            if not ip.is_global:
                return False

        return True

    except (ValueError, OSError):
        return False


def normalize_url(url):
    """Remove fragments and normalize a URL."""

    url, _ = urldefrag(url)

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return None

    if not parsed.hostname:
        return None

    # Remove default ports.
    netloc = parsed.netloc.lower()

    if parsed.scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]

    elif parsed.scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]

    path = parsed.path or "/"

    return urlunparse((
        parsed.scheme.lower(),
        netloc,
        path,
        "",
        parsed.query,
        ""
    ))


def is_same_website(url, website_url):
    """Check whether a URL belongs to the target website."""

    target = urlparse(website_url)
    current = urlparse(url)

    return current.hostname == target.hostname


# --------------------------------------------------
# ROBOTS.TXT
# --------------------------------------------------

def load_robots(website_url):
    """Read robots.txt and return a RobotFileParser."""

    robots_url = urljoin(website_url, "/robots.txt")

    parser = RobotFileParser()
    parser.set_url(robots_url)

    try:
        response = requests.get(
            robots_url,
            timeout=10,
            headers={"User-Agent": "SEOlyticsBot/1.0"}
        )

        if response.status_code == 200:
            parser.parse(response.text.splitlines())

        else:
            # If robots.txt is unavailable, parser has no rules.
            parser.parse([])

    except requests.RequestException:
        parser.parse([])

    return parser


# --------------------------------------------------
# SITEMAP DISCOVERY
# --------------------------------------------------

def discover_sitemap_urls(website_url):
    """Find URLs from the website's XML sitemap."""

    sitemap_url = urljoin(website_url, "/sitemap.xml")

    discovered_urls = []

    try:
        response = requests.get(
            sitemap_url,
            timeout=15,
            headers={"User-Agent": "SEOlyticsBot/1.0"}
        )

        if response.status_code != 200:
            return discovered_urls

        root = ElementTree.fromstring(response.content)

        for element in root.iter():
            if element.tag.endswith("loc") and element.text:
                discovered_urls.append(element.text.strip())

    except (
        requests.RequestException,
        ElementTree.ParseError,
        ValueError
    ):
        pass

    return discovered_urls


# --------------------------------------------------
# WEBSITE CRAWLER
# --------------------------------------------------

def crawl_website(
    website_url,
    max_pages=50,
    request_delay=0.5
):
    """
    Crawl internal website pages.

    Returns a list of dictionaries containing crawl data.
    """

    website_url = normalize_url(website_url)

    if not website_url:
        raise ValueError("Invalid website URL.")

    if not is_public_url(website_url):
        raise ValueError(
            "The URL must point to a publicly accessible website."
        )

    results = []

    visited = set()
    queue = deque()

    queue.append(website_url)

    # Load robots.txt.
    robots = load_robots(website_url)

    # Add sitemap URLs to the crawl queue.
    sitemap_urls = discover_sitemap_urls(website_url)

    for sitemap_url in sitemap_urls:

        sitemap_url = normalize_url(sitemap_url)

        if (
            sitemap_url
            and is_same_website(sitemap_url, website_url)
            and sitemap_url not in visited
        ):
            queue.append(sitemap_url)

    session = requests.Session()

    session.headers.update({
        "User-Agent": "SEOlyticsBot/1.0"
    })

    # --------------------------------------------------
    # CRAWL LOOP
    # --------------------------------------------------

    while queue and len(results) < max_pages:

        current_url = queue.popleft()

        current_url = normalize_url(current_url)

        if not current_url:
            continue

        if current_url in visited:
            continue

        if not is_same_website(current_url, website_url):
            continue

        visited.add(current_url)

        # Respect robots.txt.
        if not robots.can_fetch(
            "SEOlyticsBot",
            current_url
        ):
            results.append({
                "url": current_url,
                "status_code": None,
                "final_url": current_url,
                "content_type": None,
                "title": None,
                "internal_links": 0,
                "external_links": 0,
                "error": "Blocked by robots.txt",
                "html": None
            })

            continue

        try:
            time.sleep(request_delay)

            response = session.get(
                current_url,
                timeout=15,
                allow_redirects=True,
                stream=True
            )

            final_url = response.url

            # Check the final redirect destination.
            if not is_public_url(final_url):
                response.close()

                results.append({
                    "url": current_url,
                    "status_code": response.status_code,
                    "final_url": final_url,
                    "content_type": None,
                    "title": None,
                    "internal_links": 0,
                    "external_links": 0,
                    "error": "Redirected to a non-public URL",
                    "html": None
                })

                continue

            content_type = response.headers.get(
                "Content-Type",
                ""
            )

            status_code = response.status_code

            # Only parse HTML pages.
            if "text/html" not in content_type.lower():

                results.append({
                    "url": current_url,
                    "status_code": status_code,
                    "final_url": final_url,
                    "content_type": content_type,
                    "title": None,
                    "internal_links": 0,
                    "external_links": 0,
                    "error": None,
                    "html": None
                })

                response.close()
                continue

            # Limit downloaded HTML to approximately 2 MB.
            content = response.raw.read(2 * 1024 * 1024)

            response.close()

            html = content.decode(
                response.encoding or "utf-8",
                errors="replace"
            )

            soup = BeautifulSoup(
                html,
                "html.parser"
            )

            title_tag = soup.find("title")

            title = (
                title_tag.get_text(strip=True)
                if title_tag
                else ""
            )

            internal_links = 0
            external_links = 0

            # Discover links.
            for link in soup.find_all("a", href=True):

                href = link["href"].strip()

                absolute_url = urljoin(
                    final_url,
                    href
                )

                absolute_url = normalize_url(
                    absolute_url
                )

                if not absolute_url:
                    continue

                parsed_link = urlparse(absolute_url)

                # Ignore non-web resources.
                if parsed_link.scheme not in (
                    "http",
                    "https"
                ):
                    continue

                if is_same_website(
                    absolute_url,
                    website_url
                ):

                    internal_links += 1

                    if absolute_url not in visited:
                        queue.append(absolute_url)

                else:
                    external_links += 1

            results.append({
                "url": current_url,
                "status_code": status_code,
                "final_url": final_url,
                "content_type": content_type,
                "title": title,
                "internal_links": internal_links,
                "external_links": external_links,
                "error": None,
                "html": html
            })

        except requests.RequestException as error:

            results.append({
                "url": current_url,
                "status_code": None,
                "final_url": current_url,
                "content_type": None,
                "title": None,
                "internal_links": 0,
                "external_links": 0,
                "error": str(error),
                "html": None
            })

    session.close()

    return results
