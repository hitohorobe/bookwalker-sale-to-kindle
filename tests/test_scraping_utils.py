from unittest.mock import patch

from requests.models import Response

from app.utils.scraping_utils import BookwalkerScraping

CAMPAIGN_URL = "https://bookwalker.jp/campaign/53409/"


def test_is_valid_url():
    assert (
        BookwalkerScraping.is_valid_url("https://bookwalker.jp/campaign/39129/") == True
    )
    assert BookwalkerScraping.is_valid_url("https://bookwalker.jp/select/3443/") == True
    assert (
        BookwalkerScraping.is_valid_url("https://example.com/campaign/39129/") == False
    )


def test_regularize_url():
    url = "https://bookwalker.jp/campaign/39123/?detail=0&page=2"
    assert (
        BookwalkerScraping.regularize_url(url)
        == "https://bookwalker.jp/campaign/39123/?detail=1"
    )


def test_get_page(campaign_53409_response):
    with patch(
        "app.utils.scraping_utils.requests.get", return_value=campaign_53409_response
    ):
        response = BookwalkerScraping.get_page(CAMPAIGN_URL)
        assert response.status_code == 200


def test_get_page_length(campaign_53409_response):
    assert BookwalkerScraping.get_page_length(campaign_53409_response) == 3


def test_get_page_length_single_page():
    # ページネーションが無いページは1ページ
    response = Response()
    response.status_code = 200
    response._content = (
        b"<html><body><article class='t-c-general-card'></article></body></html>"
    )
    assert BookwalkerScraping.get_page_length(response) == 1


def test_get_campaign_items(campaign_53409_requests_get):
    with patch(
        "app.utils.scraping_utils.requests.get",
        side_effect=campaign_53409_requests_get,
    ):
        campaign = BookwalkerScraping.get_campaign_items(CAMPAIGN_URL)

    assert campaign is not None
    assert (
        campaign.title
        == "『劇場版 魔法少女まどか☆マギカ 〈ワルプルギスの廻天〉』新刊配信記念キャンペーン"
    )
    assert campaign.period is not None
    # 3ページ分(60 + 60 + 18)
    assert len(campaign.items) == 138

    item = campaign.items[0]
    assert item.url.startswith("https://bookwalker.jp/de")
    assert item.author == ["Magica Quartet", "ハノカゲ"]
    assert item.company == "芳文社"
    assert item.label == "まんがタイムKRコミックス"
    assert item.price == 935

    # 無料お試し版は価格0で取得される
    assert any(i.price == 0 for i in campaign.items)
