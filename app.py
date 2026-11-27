from urllib.parse import urlparse
import pandas as pd
import streamlit as st

from crawler import crawl_website
from analyzer import analyze_website

st.set_page_config(
    page_title="SEOlytics | Website SEO Auditor",
    page_icon="🔍",
    layout="wide"
)

st.title("🔍 SEOlytics")
st.caption("Website Crawler, Link Analyzer & Technical SEO Auditor")

st.session_state.setdefault("crawl_results", [])
st.session_state.setdefault("analysis_results", [])

DEFAULT_MAX_PAGES = 30
DEFAULT_REQUEST_DELAY = 0.5


def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        return (
            parsed.scheme in ("http", "https")
            and bool(parsed.hostname)
            and " " not in parsed.netloc
        )
    except ValueError:
        return False


website_url = st.text_input("Website URL", placeholder="https://example.com")
run_col, clear_col = st.columns([4, 1])
start_audit = run_col.button("Start Audit", use_container_width=True)

if clear_col.button("Clear", use_container_width=True):
    st.session_state["crawl_results"] = []
    st.session_state["analysis_results"] = []
    st.rerun()

if start_audit:
    target_url = website_url.strip()
    if not target_url or not is_valid_url(target_url):
        st.error("Enter a valid http:// or https:// URL.")
    else:
        try:
            with st.spinner("Crawling and analyzing website..."):
                crawled = crawl_website(
                    website_url=target_url,
                    max_pages=DEFAULT_MAX_PAGES,
                    request_delay=DEFAULT_REQUEST_DELAY
                )
                analyzed = analyze_website(crawled)

            st.session_state["crawl_results"] = [
                {k: v for k, v in p.items() if k != "html"} for p in crawled
            ]
            st.session_state["analysis_results"] = analyzed
            st.success(f"Audit completed: {len(analyzed)} pages analyzed.")
        except Exception as exc:
            st.error(f"Audit failed: {exc}")

crawled_pages = st.session_state["crawl_results"]
analyzed_pages = st.session_state["analysis_results"]

all_issues = [
    {
        "URL": p.get("url"),
        "Issue": issue.get("issue"),
        "Severity": issue.get("severity"),
        "Recommendation": issue.get("recommendation"),
    }
    for p in analyzed_pages
    for issue in p.get("issues", [])
]

st.divider()

if analyzed_pages:
    total = len(analyzed_pages)
    ok_count = sum(1 for p in analyzed_pages if p.get("status_code") == 200)
    avg_score = round(sum(p.get("seo_score", 0) for p in analyzed_pages) / total, 1)
    high_count = sum(1 for i in all_issues if i["Severity"] == "High")
    med_count = sum(1 for i in all_issues if i["Severity"] == "Medium")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Pages Crawled", total)
    m2.metric("Average Score", f"{avg_score}/100")
    m3.metric("High Issues", high_count)
    m4.metric("Medium Issues", med_count)

    first = crawled_pages[0] if crawled_pages else {}
    st.caption(
        f"HTTP 200: {ok_count}/{total} | "
        f"robots.txt: {'Yes' if first.get('robots_found') else 'No'} | "
        f"sitemap.xml: {'Yes' if first.get('sitemap_found') else 'No'}"
    )
else:
    st.info("Enter a website URL and click **Start Audit**.")

tab1, tab2, tab3, tab4 = st.tabs(["Issues", "Page Audit", "Links", "Export"])

with tab1:
    if all_issues:
        order = {"High": 0, "Medium": 1, "Low": 2}
        issues_df = pd.DataFrame(all_issues)
        issues_df["_ord"] = issues_df["Severity"].map(order).fillna(3)
        st.dataframe(
            issues_df.sort_values("_ord").drop(columns=["_ord"]),
            use_container_width=True,
            hide_index=True,
        )
    elif analyzed_pages:
        st.success("No issues found.")
    else:
        st.write("No audit results yet.")

with tab2:
    if analyzed_pages:
        selected_url = st.selectbox("Select page", [p.get("url", "") for p in analyzed_pages])
        page = next(p for p in analyzed_pages if p.get("url") == selected_url)

        c1, c2, c3 = st.columns(3)
        c1.write(f"**URL:** {page.get('url')}")
        c1.write(f"**Status:** {page.get('status_code')} (Redirects: {page.get('redirect_count')})")
        c1.write(f"**Response Time:** {page.get('response_time_ms')} ms")
        c1.write(f"**HTTPS:** {'Yes' if page.get('is_https') else 'No'}")
        c1.write(f"**SEO Score:** {page.get('seo_score')}/100")

        c2.write(f"**Title ({page.get('title_length')}):** {page.get('title') or 'Missing'}")
        c2.write(f"**Meta Desc ({page.get('meta_description_length')}):** {page.get('meta_description') or 'Missing'}")
        c2.write(f"**H1 ({page.get('h1_count')}):** {page.get('h1') or 'Missing'}")
        c2.write(f"**Canonical:** {page.get('canonical') or 'Missing'}")

        c3.write(f"**Word Count:** {page.get('word_count')}")
        c3.write(f"**Images (Missing Alt):** {page.get('image_count')} ({page.get('images_without_alt')})")
        c3.write(f"**Meta Robots:** {page.get('meta_robots') or 'Default'}")
        c3.write(f"**Schema:** {', '.join(page.get('schema_types') or []) or 'None'}")
        c3.write(f"**Top Terms:** {', '.join(page.get('top_keywords') or []) or 'N/A'}")

        if page.get("issues"):
            st.divider()
            st.dataframe(pd.DataFrame(page["issues"]), use_container_width=True, hide_index=True)
    else:
        st.write("No audit results yet.")

with tab3:
    if analyzed_pages:
        link_rows = [
            {
                "URL": p.get("url"),
                "Incoming Internal": p.get("incoming_internal_links", 0),
                "Outgoing Internal": p.get("internal_links", 0),
                "Outgoing External": p.get("external_links", 0),
            }
            for p in analyzed_pages
        ]
        st.dataframe(pd.DataFrame(link_rows), use_container_width=True, hide_index=True)

        link_url = st.selectbox(
            "Inspect outgoing links",
            [p.get("url", "") for p in analyzed_pages],
            key="outgoing_url_select",
        )
        link_page = next(p for p in analyzed_pages if p.get("url") == link_url)
        if link_page.get("outgoing_links_list"):
            st.dataframe(pd.DataFrame(link_page["outgoing_links_list"]), use_container_width=True, hide_index=True)
    else:
        st.write("No audit results yet.")

with tab4:
    if analyzed_pages:
        page_df = pd.DataFrame([
            {
                "URL": p.get("url"),
                "Score": p.get("seo_score"),
                "Status": p.get("status_code"),
                "Response_ms": p.get("response_time_ms"),
                "Title": p.get("title"),
                "Title_Len": p.get("title_length"),
                "Meta_Desc_Len": p.get("meta_description_length"),
                "H1_Count": p.get("h1_count"),
                "Words": p.get("word_count"),
                "Images": p.get("image_count"),
                "Missing_Alt": p.get("images_without_alt"),
                "Schema": ", ".join(p.get("schema_types") or []),
                "Incoming_Links": p.get("incoming_internal_links"),
                "Outgoing_Internal": p.get("internal_links"),
                "Outgoing_External": p.get("external_links"),
            }
            for p in analyzed_pages
        ])
        st.download_button(
            "Download Page Audit CSV",
            data=page_df.to_csv(index=False).encode("utf-8"),
            file_name="page_audit.csv",
            mime="text/csv",
        )

        issues_df = pd.DataFrame(all_issues, columns=["URL", "Issue", "Severity", "Recommendation"])
        st.download_button(
            "Download Issues CSV",
            data=issues_df.to_csv(index=False).encode("utf-8"),
            file_name="seo_issues.csv",
            mime="text/csv",
        )
    else:
        st.info("Run an audit first to export CSV files.")