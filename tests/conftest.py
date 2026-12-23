from pathlib import Path

import pytest
from requests.models import Response

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def make_response(html: str, status: int = 200, url: str = "") -> Response:
    r = Response()
    r.status_code = status
    r._content = html.encode("utf-8")
    r.encoding = "utf-8"
    r.url = url
    return r


def _load_campaign_53409(page: int) -> Response:
    html = (FIXTURES_DIR / f"campaign_53409_page{page}.html").read_text(
        encoding="utf-8"
    )
    return make_response(
        html, url=f"https://bookwalker.jp/campaign/53409/?detail=1&page={page}"
    )


@pytest.fixture
def campaign_53409_response():
    """新デザイン(2026年12月時点)のキャンペーンページ 1ページ目"""
    return _load_campaign_53409(1)


@pytest.fixture
def campaign_53409_requests_get():
    """requests.get の代わりに、URLのpage=Nに応じたfixtureを返す関数"""
    import re

    def _get(url, *args, **kwargs):
        match = re.search(r"[?&]page=([0-9]+)", url)
        page = int(match.group(1)) if match else 1
        return _load_campaign_53409(page)

    return _get
