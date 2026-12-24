import json
from unittest.mock import patch

from app.utils.bitly_utils import make_url_list, shorten_url, unique_asins
from tests.conftest import make_response


def test_shorten_url():
    url = "https://www.amazon.co.jp/b?node=203879213051"
    fake_response = make_response(
        json.dumps({"link": "https://amzn.to/dummy1234"}), status=200
    )

    with patch("app.utils.bitly_utils.requests.post", return_value=fake_response):
        shortened_url = shorten_url(url)

    assert shortened_url.startswith("https://amzn.to/")


def test_unique_asins():
    asins = ["B001", "B002", "B001", "", None, "B003", "B002"]
    assert unique_asins(asins) == ["B001", "B002", "B003"]


def test_make_url_list(monkeypatch):
    monkeypatch.setenv("AMAZON_TAG", "dummy-22")
    # 先頭が空でもエラーにならず、重複は1件にまとめる
    url_list = make_url_list(["", "B001", "B002", "B001"])
    assert len(url_list) == 1
    assert url_list[0].endswith("hidden-keywords=B001|B002|")

    # 重複を除いた後のasinで120件ごとに区切る
    asins = [f"B{i:03d}" for i in range(121)] + ["B000"]
    url_list = make_url_list(asins)
    assert len(url_list) == 2
    assert url_list[0].count("|") == 120
    assert url_list[1].endswith("hidden-keywords=B120|")
