"""Source text boundaries with fictional HTML and no external network or AI."""

import gzip
import logging
from pathlib import Path

import httpx
import pytest
from app.core.source_config import ArticleExtractionPolicy, SourceConfig, load_source_config
from app.models import ContentOrigin
from app.services.article_extractor import (
    MAX_HTML_BYTES,
    MAX_ROBOTS_BYTES,
    MAX_TEXT_CHARACTERS,
    ArticleExtractor,
    clean_text,
)

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/html/public_article.html").read_bytes()
EXCERPT = "Nội dung tiếng Việt giả lập dùng để kiểm tra bản trích RSS. " * 5
URL = "https://example.com/news/article"
ROBOTS = "User-agent: *\nDisallow: /news/private/\n"


@pytest.fixture
def source() -> SourceConfig:
    original = load_source_config(ROOT / "config/sources.json")[0]
    return SourceConfig.model_validate_json(
        original.model_copy(
            update={
                "name": "Fictional fixture",
                "rss_url": "https://example.com/feed.xml",
                "official_rss_url": "https://example.com/rss",
                "robots_url": "https://example.com/robots.txt",
                "allowed_hosts": ["example.com"],
                "article_extraction_allowed": True,
                "article_extraction": ArticleExtractionPolicy(
                    public_path_prefixes=["/news/"],
                    content_selector="article.news-body",
                    review_note="Fictional public fixture only; no publisher permissions implied.",
                ),
            }
        ).model_dump_json()
    )


def run_extraction(source, handler, *, url=URL, excerpt=EXCERPT, title=""):
    requests = []
    waits = []

    def transport(request):
        requests.append(request)
        assert request.headers["User-Agent"].startswith("VietnameseNewsSummarization/")
        assert request.extensions["timeout"]["read"] == 15.0
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return handler(request)

    with httpx.Client(transport=httpx.MockTransport(transport), follow_redirects=True) as client:
        result = ArticleExtractor(client, sleep=waits.append).extract(
            url, excerpt, source, title=title, source_id=7, article_id=11, job_id=13
        )
    return result, requests, waits


def html_response(request):
    return httpx.Response(200, content=HTML, headers={"Content-Type": "text/html; charset=utf-8"})


def test_permitted_extraction_cleans_fixture(source):
    result, requests, _ = run_extraction(source, html_response)
    assert result.usable and result.content_origin == ContentOrigin.EXTRACTED
    assert result.failure_reason is None
    assert result.text.startswith("Thư viện cộng đồng")
    assert "dữ liệu hư cấu" in result.text
    assert result.text.count("\n\n") == 1
    assert result.publisher_meta == {
        "article:section": ["Giáo dục"],
        "its_subsection": ["giao-duc"],
        "news_keywords": ["thư viện, đọc sách"],
        "article:tag": ["thư viện", "đọc sách"],
        "its_tag": ["cộng đồng"],
        "its_type": ["text"],
        "its_wordcount": ["83"],
    }
    assert "KHÔNG LẤY" not in result.text
    assert "SECRET_SCRIPT" not in result.text
    assert "<" not in result.text
    assert [request.url.path for request in requests] == ["/robots.txt", "/news/article"]


def test_extraction_disabled_makes_no_requests(source):
    source = source.model_copy(update={"article_extraction_allowed": False})
    result, requests, waits = run_extraction(source, html_response)
    assert not result.usable and result.content_origin == ContentOrigin.RSS_EXCERPT
    assert result.failure_reason == "rss_excerpt_only; extraction_disabled"
    assert requests == waits == []


@pytest.mark.parametrize("change", [{"is_active": False}, {"review_status": "reuse_unresolved"}])
def test_no_fallback_reuse_for_unreviewed_source(source, change):
    result, requests, _ = run_extraction(source.model_copy(update=change), html_response)
    assert result.text is result.content_origin is None
    assert not result.usable and result.failure_reason == "source_not_permitted"
    assert requests == []


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/news/article",
        "http://example.com/news/article",
        "https://user:secret@example.com/news/article",
        "https://example.com:444/news/article",
        "https://example.com/private/article",
        "https://example.com/newspaper/article",
        "https://example.com/news/%2e%2e/private",
        "https://example.com/news/%252e%252e/private",
        "https://example.com/news/%5cprivate",
        "https://example.com/news/%00private",
    ],
)
def test_unreviewed_url_is_never_requested(source, url):
    result, requests, _ = run_extraction(source, html_response, url=url)
    assert result.content_origin == ContentOrigin.RSS_EXCERPT
    assert result.failure_reason == "rss_excerpt_only; url_blocked"
    assert requests == []


@pytest.mark.parametrize(
    "destination, reason",
    [
        ("https://evil.example/leak?key=SECRET", "url_blocked"),
        ("http://example.com/news/article", "url_blocked"),
        ("/private/article", "url_blocked"),
        ("/news/private/article", "robots_blocked"),
    ],
)
def test_blocked_redirect_is_not_followed(source, destination, reason):
    result, requests, _ = run_extraction(
        source, lambda _: httpx.Response(302, headers={"Location": destination})
    )
    assert not result.usable and result.failure_reason == f"rss_excerpt_only; {reason}"
    assert len(requests) == 2


def test_allowed_redirect_and_robots_cache(source):
    requests = []

    def handler(request):
        requests.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if request.url.path == "/news/article":
            return httpx.Response(302, headers={"Location": "/news/final"})
        return html_response(request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        extractor = ArticleExtractor(client, sleep=lambda _: None)
        assert extractor.extract(URL, None, source).usable
        assert extractor.extract(URL, None, source).usable
    assert requests.count("/robots.txt") == 1
    assert requests.count("/news/final") == 2


@pytest.mark.parametrize(
    "failure, reason",
    [
        ("timeout", "timeout"),
        ("transport", "transport_error"),
        (429, "http_attempt_limit"),
        (503, "http_attempt_limit"),
        (403, "access_denied"),
        (404, "http_error"),
        (302, "redirect_attempt_limit"),
    ],
)
def test_http_failures_fall_back_with_bounded_requests(source, failure, reason):
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("https://user:SECRET@host/payload", request=request)
        if failure == "transport":
            raise httpx.ConnectError("SECRET_DSN", request=request)
        return httpx.Response(failure, headers={"Location": "/news/loop", "Retry-After": "0"})

    result, requests, _ = run_extraction(source, handler)
    assert not result.usable and result.text == EXCERPT.strip()
    assert result.failure_reason == f"rss_excerpt_only; {reason}"
    assert len(requests) == (2 if failure in {403, 404} else 4)


@pytest.mark.parametrize(
    "payload, content_type, reason",
    [
        (
            (ROOT / "tests/fixtures/html/missing_body.html").read_bytes(),
            "text/html",
            "missing_article_body",
        ),
        (b"SECRET_PAYLOAD", "application/json", "unexpected_content_type"),
    ],
)
def test_unusable_html_falls_back(source, payload, content_type, reason):
    result, _, _ = run_extraction(
        source,
        lambda _: httpx.Response(200, content=payload, headers={"Content-Type": content_type}),
    )
    assert not result.usable and result.content_origin == ContentOrigin.RSS_EXCERPT
    assert result.failure_reason == f"rss_excerpt_only; {reason}"


@pytest.mark.parametrize("length", [0, 199, 200, 201])
def test_no_excerpt_length_is_eligible(source, length):
    source = source.model_copy(update={"article_extraction_allowed": False})
    result, requests, _ = run_extraction(source, html_response, excerpt="á" * length)
    assert not result.usable
    assert result.content_origin == (ContentOrigin.RSS_EXCERPT if length else None)
    assert result.text == ("á" * length or None)
    reason = "rss_excerpt_only" if length else "missing_text"
    assert result.failure_reason == f"{reason}; extraction_disabled"
    assert requests == []


def test_empty_markup_has_null_origin(source):
    source = source.model_copy(update={"article_extraction_allowed": False})
    result, _, _ = run_extraction(source, html_response, excerpt="<script>SECRET</script>  \x00")
    assert result.text is result.content_origin is None


def test_short_extracted_text_keeps_provenance_without_excerpt(source):
    result, _, _ = run_extraction(
        source,
        lambda _: httpx.Response(
            200,
            text="<article class='news-body'>Đoạn ngắn.</article>",
            headers={"Content-Type": "text/html"},
        ),
        excerpt=EXCERPT,
    )
    assert result.text == "Đoạn ngắn." and result.content_origin == ContentOrigin.EXTRACTED
    assert not result.usable
    assert result.failure_reason == "too_few_words; too_few_sentences; low_rss_overlap"


def test_malformed_redirect_uses_redacted_fallback(source):
    result, requests, _ = run_extraction(
        source, lambda _: httpx.Response(302, headers={"Location": "https://["})
    )
    assert not result.usable and result.failure_reason == "rss_excerpt_only; invalid_redirect"
    assert len(requests) == 2


def test_retained_text_cap():
    assert clean_text("<p>" + "ộ" * 30_000 + "</p>") == "ộ" * MAX_TEXT_CHARACTERS


@pytest.mark.parametrize("compressed", [False, True])
def test_decoded_response_size_cap(source, compressed):
    payload = b"x" * (MAX_HTML_BYTES + 1)
    headers = {"Content-Type": "text/html"}
    if compressed:
        payload = gzip.compress(payload)
        headers["Content-Encoding"] = "gzip"
    result, requests, _ = run_extraction(
        source, lambda _: httpx.Response(200, content=payload, headers=headers)
    )
    assert not result.usable and result.failure_reason == "rss_excerpt_only; response_too_large"
    assert len(requests) == 2


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(403),
        httpx.Response(200, content=b"x" * (MAX_ROBOTS_BYTES + 1)),
        httpx.Response(302, headers={"Location": "https://evil.example/robots.txt"}),
    ],
)
def test_robots_unavailable_never_fetches_article(source, response):
    requests = []

    def handler(request):
        requests.append(request)
        return response

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = ArticleExtractor(client, sleep=lambda _: None).extract(URL, EXCERPT, source)
    assert result.failure_reason == "rss_excerpt_only; robots_unavailable"
    assert len(requests) == 1 and requests[0].url.path == "/robots.txt"


def test_logging_keeps_context_without_payloads(source, caplog):
    with caplog.at_level(logging.INFO, logger="app.services.article_extractor"):
        result, _, _ = run_extraction(source, lambda _: httpx.Response(403, text="SECRET_PAYLOAD"))
    record = caplog.records[-1]
    assert (record.source_id, record.article_id, record.job_id) == (7, 11, 13)
    assert record.failure_class == result.failure_reason == "rss_excerpt_only; access_denied"
    assert "SECRET" not in caplog.text and EXCERPT not in caplog.text and URL not in caplog.text


def test_metadata_backfill_is_separate_from_full_text_extraction(source):
    source = source.model_copy(update={"article_extraction_allowed": False})
    requests = []

    def handler(request):
        requests.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(
            200,
            text='<meta property="og:image" content="https://cdn.example.com/lead.jpg">',
            headers={"Content-Type": "text/html"},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert (
            ArticleExtractor(client, sleep=lambda _: None).fetch_image_metadata(URL, source)
            == "https://cdn.example.com/lead.jpg"
        )
    assert requests == ["/robots.txt", "/news/article"]


def test_metadata_backfill_obeys_robots(source):
    requests = []

    def handler(request):
        requests.append(request.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /\n")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert (
            ArticleExtractor(client, sleep=lambda _: None).fetch_image_metadata(URL, source) is None
        )
    assert requests == ["/robots.txt"]


def test_extraction_carries_page_image(source):
    markup = b'<meta property="og:image" content="https://cdn.example.com/a.jpg">' + HTML
    result, _, _ = run_extraction(
        source, lambda _: httpx.Response(200, content=markup, headers={"Content-Type": "text/html"})
    )
    assert result.usable and result.image_url == "https://cdn.example.com/a.jpg"


def test_page_parsed_once_and_media_hint_blocks_inference(source, monkeypatch):
    from bs4 import BeautifulSoup

    parsed = []

    def parse(payload, parser):
        parsed.append(payload)
        return BeautifulSoup(payload, parser)

    monkeypatch.setattr("app.services.article_extractor.BeautifulSoup", parse)
    monkeypatch.setattr("app.services.article_images.BeautifulSoup", parse)
    page = HTML.replace(b'content="text"', b'content="video"')
    result, _, _ = run_extraction(
        source,
        lambda _: httpx.Response(200, content=page, headers={"Content-Type": "text/html"}),
        excerpt=None,
    )
    assert parsed == [page]
    assert result.content_origin == ContentOrigin.EXTRACTED
    assert result.failure_reason == "media_content_type"


def test_redirect_to_photo_page_fails_gate(source):
    def handler(request):
        if request.url.path == "/news/article":
            return httpx.Response(302, headers={"Location": "/news/photo/album"})
        return html_response(request)

    result, _, _ = run_extraction(source, handler, excerpt=None)
    assert result.failure_reason == "media_url"


@pytest.mark.parametrize(
    ("fixture", "title", "excerpt", "reason"),
    [
        (
            "hidden_faces.html",
            "Bao nhiêu khuôn mặt ẩn trong bức tranh?",
            "Quan sát bức tranh để nhận ra từng khuôn mặt ẩn trong tán lá.",
            "quiz_or_puzzle",
        ),
        (
            "number_puzzle.html",
            "Bạn có thể tìm số còn thiếu trong dãy số?",
            "Các số trên những tấm thẻ được xếp theo một quy luật.",
            "quiz_or_puzzle",
        ),
        (
            "question_news.html",
            "Vì sao trường đổi lịch thi trắc nghiệm?",
            "Nhà trường vừa công bố lịch thi mới để học sinh kịp chuẩn bị.",
            None,
        ),
    ],
)
def test_quiz_and_puzzle_gate(source, fixture, title, excerpt, reason):
    page = (ROOT / "tests/fixtures/html" / fixture).read_bytes()
    result, _, _ = run_extraction(
        source,
        lambda _: httpx.Response(200, content=page, headers={"Content-Type": "text/html"}),
        title=title,
        excerpt=excerpt,
    )
    assert result.content_origin == ContentOrigin.EXTRACTED
    assert result.usable == (reason is None)
    assert result.failure_reason == reason
