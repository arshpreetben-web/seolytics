import re
import json
from collections import Counter
from bs4 import BeautifulSoup


STOPWORDS = {
    "the", "and", "for", "are", "but", "not", "you", "all", "can", "had",
    "her", "was", "one", "our", "out", "day", "get", "has", "him", "his",
    "how", "its", "may", "new", "now", "old", "see", "two", "way", "who",
    "boy", "did", "let", "put", "say", "she", "too", "use", "with", "from",
    "that", "this", "have", "they", "will", "your", "what", "when", "where",
    "which", "more", "some", "into", "than", "then", "them", "been", "were",
    "about", "would", "there", "their", "could", "other", "also", "just"
}

SEVERITY_PENALTIES = {
    "High": 25,
    "Medium": 12,
    "Low": 5
}


def extract_schema_types(soup):
    """Detect JSON-LD schema types on the page."""
    schema_types = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict):
                    if "@graph" in item and isinstance(item["@graph"], list):
                        for node in item["@graph"]:
                            if isinstance(node, dict) and node.get("@type"):
                                schema_types.append(str(node["@type"]))
                    elif item.get("@type"):
                        schema_types.append(str(item["@type"]))
        except (json.JSONDecodeError, TypeError):
            continue
    return schema_types


def _calculate_score(issues):
    penalty = sum(SEVERITY_PENALTIES.get(issue.get("severity"), 5) for issue in issues)
    return max(0, 100 - penalty)


def analyze_page(page):
    """Analyze one crawled webpage and return technical + on-page SEO metrics."""
    html = page.get("html")
    url = page.get("url") or ""
    final_url = page.get("final_url") or url

    result = {
        "url": url,
        "final_url": final_url,
        "status_code": page.get("status_code"),
        "redirect_count": page.get("redirect_count", 0),
        "response_time_ms": page.get("response_time_ms"),
        "is_https": final_url.startswith("https://"),
        "title": page.get("title") or "",
        "title_length": 0,
        "meta_description": "",
        "meta_description_length": 0,
        "h1": "",
        "h1_count": 0,
        "canonical": "",
        "meta_robots": "",
        "og_title": "",
        "og_description": "",
        "schema_types": [],
        "word_count": 0,
        "top_keywords": [],
        "image_count": 0,
        "images_without_alt": 0,
        "internal_links": page.get("internal_links", 0),
        "external_links": page.get("external_links", 0),
        "incoming_internal_links": 0,
        "outgoing_links_list": page.get("outgoing_links_list", []),
        "seo_score": 100,
        "issues": [],
        "error": page.get("error")
    }

    if not result["is_https"]:
        result["issues"].append({
            "issue": "Page not served over HTTPS",
            "severity": "High",
            "recommendation": "Enable SSL/TLS and enforce HTTPS redirects across all pages."
        })

    if not html:
        if page.get("error"):
            result["issues"].append({
                "issue": page["error"],
                "severity": "High",
                "recommendation": "Check whether the page is accessible and allowed to be crawled."
            })
        elif page.get("status_code") != 200:
            result["issues"].append({
                "issue": f"Page returned HTTP {page.get('status_code')}",
                "severity": "High",
                "recommendation": "Investigate non-200 status codes (such as 404 broken links or redirect loops)."
            })
        result["seo_score"] = _calculate_score(result["issues"])
        return result

    soup = BeautifulSoup(html, "html.parser")

    # Title check
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""
    result["title"] = title
    result["title_length"] = len(title)

    if not title:
        result["issues"].append({
            "issue": "Missing page title",
            "severity": "High",
            "recommendation": "Add a descriptive <title> tag aligned with the primary keyword (30-60 chars)."
        })
    elif len(title) < 30:
        result["issues"].append({
            "issue": "Title may be too short",
            "severity": "Low",
            "recommendation": "Expand the title to better reflect the topic and search intent."
        })
    elif len(title) > 60:
        result["issues"].append({
            "issue": "Title may be too long",
            "severity": "Low",
            "recommendation": "Shorten the title so search engines do not truncate it."
        })

    # Meta description check
    desc_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    description = (desc_tag.get("content") or "").strip() if desc_tag else ""
    result["meta_description"] = description
    result["meta_description_length"] = len(description)

    if not description:
        result["issues"].append({
            "issue": "Missing meta description",
            "severity": "Medium",
            "recommendation": "Write a concise meta description (~70-160 chars) to improve search CTR."
        })
    elif len(description) < 70:
        result["issues"].append({
            "issue": "Meta description may be too short",
            "severity": "Low",
            "recommendation": "Add helpful context or value so users click from search results."
        })
    elif len(description) > 160:
        result["issues"].append({
            "issue": "Meta description may be too long",
            "severity": "Low",
            "recommendation": "Trim the meta description so it displays cleanly on SERPs."
        })

    # H1 heading check
    h1_tags = soup.find_all("h1")
    result["h1_count"] = len(h1_tags)
    if h1_tags:
        result["h1"] = h1_tags[0].get_text(strip=True)

    if len(h1_tags) == 0:
        result["issues"].append({
            "issue": "Missing H1 heading",
            "severity": "Medium",
            "recommendation": "Add a clear H1 heading representing the primary page topic."
        })
    elif len(h1_tags) > 1:
        result["issues"].append({
            "issue": "Multiple H1 headings",
            "severity": "Low",
            "recommendation": "Keep one primary H1 and structure subheadings with H2/H3 tags."
        })

    # Image alt text check
    images = soup.find_all("img")
    result["image_count"] = len(images)
    missing_alt = sum(
        1 for img in images
        if img.get("alt") is None or not str(img.get("alt")).strip()
    )
    result["images_without_alt"] = missing_alt

    if missing_alt > 0:
        result["issues"].append({
            "issue": f"{missing_alt} images missing alt text",
            "severity": "Medium",
            "recommendation": "Add descriptive alt text for informative images to support accessibility and image SEO."
        })

    # Canonical check
    canonical_tag = soup.find(
        "link",
        rel=lambda val: val and "canonical" in [v.lower() for v in (val if isinstance(val, list) else [val])]
    )
    canonical = (canonical_tag.get("href") or "").strip() if canonical_tag else ""
    result["canonical"] = canonical

    if not canonical:
        result["issues"].append({
            "issue": "Missing canonical tag",
            "severity": "Low",
            "recommendation": "Add a canonical URL to clarify the preferred version of the page."
        })

    # Robots meta & X-Robots-Tag header check
    robots_tag = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
    robots_content = ((robots_tag.get("content") or "") if robots_tag else "").strip().lower()
    result["meta_robots"] = robots_content

    if "noindex" in robots_content:
        result["issues"].append({
            "issue": "Page contains noindex directive",
            "severity": "High",
            "recommendation": "Confirm whether this page should be excluded from search engine indexes."
        })

    headers = page.get("headers") or {}
    x_robots = ""
    for k, v in headers.items():
        if str(k).lower() == "x-robots-tag":
            x_robots = str(v or "").lower()
            break

    if "noindex" in x_robots:
        result["issues"].append({
            "issue": "X-Robots-Tag contains noindex",
            "severity": "High",
            "recommendation": "Review HTTP headers to ensure indexable pages are not blocked by X-Robots-Tag."
        })

    # Open Graph & JSON-LD Schema
    og_title_tag = soup.find("meta", property="og:title")
    og_desc_tag = soup.find("meta", property="og:description")
    result["og_title"] = (og_title_tag.get("content") or "").strip() if og_title_tag else ""
    result["og_description"] = (og_desc_tag.get("content") or "").strip() if og_desc_tag else ""

    schema_types = extract_schema_types(soup)
    result["schema_types"] = schema_types
    if not schema_types:
        result["issues"].append({
            "issue": "No JSON-LD Schema markup detected",
            "severity": "Low",
            "recommendation": "Add JSON-LD schema (Article, FAQPage, Organization, BreadcrumbList) for rich snippets."
        })

    # Server response time check
    resp_ms = result["response_time_ms"]
    if resp_ms is not None and resp_ms > 1500:
        result["issues"].append({
            "issue": f"Slow server response ({resp_ms} ms)",
            "severity": "Medium",
            "recommendation": "Enable caching, optimize assets/database, or use Cloudflare CDN."
        })

    # Internal link flow check
    if result["internal_links"] == 0:
        result["issues"].append({
            "issue": "No outgoing internal links found",
            "severity": "Low",
            "recommendation": "Add relevant internal links to guide crawlers and users to related pages."
        })

    # Word count & top terms
    for element in soup(["script", "style", "noscript"]):
        element.decompose()

    text = soup.get_text(separator=" ", strip=True)
    words = text.split()
    result["word_count"] = len(words)

    if len(words) < 100:
        result["issues"].append({
            "issue": "Low visible text content",
            "severity": "Low",
            "recommendation": "Add thorough, helpful content aligned with target keywords and search intent."
        })

    tokens = [
        w.lower() for w in re.findall(r"[a-zA-Z]{3,}", text)
        if w.lower() not in STOPWORDS
    ]
    result["top_keywords"] = [kw for kw, _ in Counter(tokens).most_common(6)]

    result["seo_score"] = _calculate_score(result["issues"])
    return result


def analyze_website(crawled_pages):
    """Analyze all crawled pages plus site-wide link graph & duplicate title checks."""
    analyzed_pages = [analyze_page(page) for page in crawled_pages]

    # Count incoming internal links across crawled pages
    incoming_counts = Counter()
    for page in analyzed_pages:
        for link_item in page.get("outgoing_links_list", []):
            if link_item.get("type") == "Internal":
                target = link_item.get("target_url")
                if target and target != page.get("url"):
                    incoming_counts[target] += 1

    # Detect duplicate titles across pages
    title_counts = Counter(
        p["title"].strip().lower()
        for p in analyzed_pages
        if p.get("title") and p["title"].strip()
    )

    for idx, page in enumerate(analyzed_pages):
        page_url = page.get("url")
        inc = incoming_counts.get(page_url, 0)
        page["incoming_internal_links"] = inc

        # Flag non-homepage crawled pages with zero incoming internal links
        if idx > 0 and inc == 0 and page.get("status_code") == 200:
            page["issues"].append({
                "issue": "Zero incoming internal links in crawl",
                "severity": "Medium",
                "recommendation": "Link to this page from navigation, hub pages, or related articles to improve crawl depth."
            })

        t = (page.get("title") or "").strip().lower()
        if t and title_counts[t] > 1:
            page["issues"].append({
                "issue": "Duplicate page title across site",
                "severity": "Medium",
                "recommendation": "Write a unique title tag for each page so pages do not compete against each other."
            })

        page["seo_score"] = _calculate_score(page["issues"])

    return analyzed_pages