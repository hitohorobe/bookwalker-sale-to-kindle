import os
import re
import unicodedata
from datetime import datetime
from logging import getLogger
from typing import Optional

import requests
from bs4 import BeautifulSoup, Tag
from requests import Response

from app.schemas.bookwalker_schemas import (
    BookwalkerCampaignSchema,
    BookwalkerItemSchema,
)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3"
BOOKWALKER_CAMPAIGN_URL = "https://bookwalker.jp/campaign/"
TIMEOUT = 10

# 商品名に含まれていたら無視するキーワード一覧
IGNORE_KEYWORDS = ["分冊版"]

# 期間限定無料版を表す【】(例:【期間限定　無料お試し版】)
FREE_TRIAL_PATTERN = re.compile(r"【[^】]*無料[^】]*】")

logger = getLogger(__name__)


class BookwalkerScraping:
    """
    bookwalkerのキャンペーンページをスクレイピングするクラス
    - is_valid_url: URLが正しいかどうかを判定する
    - regularize_url: URLを正規化する
    - get_page: URLからページを取得する
    - get_page_length: キャンペーンのページが何ページあるか取得する
    - get_campaign_items: キャンペーンページの商品情報を取得して一覧で返す

    *ページ取得回数を削減するため、requestsを使って取得したレスポンスを引数に取るようにしている
    """

    def __init__(self) -> None:
        pass

    @classmethod
    def is_valid_url(cls, url: str) -> bool:
        """
        入力されたURLがBOOKWALKER_CAMPAIGN_URL以下のURLかどうかを判定する
        """
        is_str = isinstance(url, str)
        if not is_str:
            return False

        url = re.sub(r"\?.*", "", url)
        if not url.endswith("/"):
            url += "/"

        is_valid_domain = re.match(r"https://bookwalker.jp/.+?/[0-9]+/.*$", url)
        if not is_valid_domain:
            logger.error(f"Invalid URL: {url}")
            return False
        return True

    @classmethod
    def regularize_url(cls, url: str) -> str:
        """
        URLを正規化する
        - ドメイン検証
        - クエリパラメータ削除
        - 末尾に"?detail=1"を付与する
        """
        if not cls.is_valid_url(url):
            return ""
        url = re.sub(r"\?.*", "", url)
        if not url.endswith("/"):
            url += "/"
        url += "?detail=1"
        return url

    @classmethod
    def get_page(cls, url: str) -> Optional[Response]:
        """
        URLからページの中身を取得する
        """
        headers = {"User-Agent": USER_AGENT}
        try:
            response = requests.get(url, headers=headers, timeout=TIMEOUT)
            if response.status_code != 200:
                logger.error(f"Error: {response.status_code}")
                return None
            return response
        except TimeoutError as e:
            logger.error(f"TimeoutError: {e}")
            return None
        except requests.exceptions.RequestException as e:
            logger.error(f"Error: {e}")
            return None
        except Exception as e:
            logger.error(f"Error: {e}")
            return None

    @classmethod
    def get_page_length(cls, response: Optional[Response]) -> int:
        """
        キャンペーンのページが何ページあるか取得する
        - ページ選択の<select>の各optionのdata-page
        - ページネーションリンクのhref(?page=N)
        の最大値を返す。ページネーションが無ければ1
        """
        is_valid_response = isinstance(response, Response)
        if not is_valid_response:
            return 0

        if response.status_code != 200:
            return 0
        soup = BeautifulSoup(response.text, "html.parser")
        page_numbers: list[int] = []
        for option in soup.select("select.js-pager-pagination-select option"):
            page = option.get("data-page") or option.get("value")
            if isinstance(page, str) and page.isdigit():
                page_numbers.append(int(page))
        for link in soup.select("a.js-pager-pagination-page"):
            href = link.get("href")
            if not isinstance(href, str):
                continue
            match = re.search(r"[?&]page=([0-9]+)", href)
            if match:
                page_numbers.append(int(match.group(1)))
        if len(page_numbers) == 0:
            return 1
        return max(page_numbers)

    @classmethod
    def _get_data_texts(cls, card: Tag, action_label: str) -> list[str]:
        """
        カード内の著者・レーベル・出版社などのリンクテキストを取得する
        """
        return [
            link.get_text(strip=True)
            for link in card.select(
                f'a.t-c-general-card__data-link[data-action-label="{action_label}"]'
            )
            if link.get_text(strip=True)
        ]

    @classmethod
    def _parse_price(cls, card: Tag) -> Optional[int]:
        """
        カードから税込価格を取得する。無料の場合は0
        """
        price_tag = card.select_one(".t-c-card-action-parts-price__text")
        if price_tag is None:
            return None
        if "--free" in (price_tag.get("class") or []):
            return 0
        # <small>円 (税込)</small> を除いた数値部分だけを取り出す
        match = re.search(r"[0-9,]+", price_tag.get_text())
        if match is None:
            return None
        return int(match.group(0).replace(",", ""))

    @classmethod
    def _parse_period(cls, card: Tag) -> Optional[datetime]:
        """
        カードからセール終了日時を取得する
        <time datetime="YYYY-MM-DD HH:MM">
        """
        time_tag = card.select_one(".t-c-card-action-parts-date time")
        if time_tag is None:
            return None
        value = time_tag.get("datetime")
        if not isinstance(value, str):
            return None
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(value.strip(), fmt)
            except ValueError:
                continue
        return None

    @classmethod
    def _parse_item(cls, card: Tag) -> Optional[BookwalkerItemSchema]:
        """
        商品カード(article.t-c-general-card)から商品情報を取得する
        """
        title_link = card.select_one("a.t-o-heading-book-title__link")
        if title_link is None:
            return None
        item_title = title_link.get_text(strip=True)
        href = title_link.get("href")
        item_url = href if isinstance(href, str) else ""

        item_price = cls._parse_price(card)
        if item_price is None:
            logger.warning(f"Price not found: {item_title}")
            return None

        companies = cls._get_data_texts(card, "publisher")
        labels = cls._get_data_texts(card, "label")
        return BookwalkerItemSchema(
            title=item_title,
            url=item_url,
            author=cls._get_data_texts(card, "author"),
            company=companies[0] if companies else "",
            label=labels[0] if labels else "",
            price=item_price,
        )

    @classmethod
    def is_free_trial(cls, title: str) -> bool:
        """
        期間限定無料版かどうかを商品名から判定する
        """
        return FREE_TRIAL_PATTERN.search(title) is not None

    @classmethod
    def normalize_title(cls, title: str) -> str:
        """
        同じ作品かどうかを比較するために商品名を正規化する
        - 期間限定無料版を表す【】を削除する(【新装完全版】などの版の違いは残す)
        - 全角/半角を統一し、空白を詰める
        """
        title = FREE_TRIAL_PATTERN.sub("", title)
        title = unicodedata.normalize("NFKC", title)
        return re.sub(r"\s+", "", title)

    @classmethod
    def remove_duplicate_items(
        cls, items: list[BookwalkerItemSchema]
    ) -> list[BookwalkerItemSchema]:
        """
        同じ作品の重複を取り除く
        - 期間限定無料版と通常版が両方ある場合は期間限定無料版を除く
        - 同じ作品が複数ある場合は最初の1件だけ残す
        """
        paid_titles = {
            cls.normalize_title(item.title)
            for item in items
            if not cls.is_free_trial(item.title)
        }
        seen: set[tuple[str, bool]] = set()
        unique_items = []
        for item in items:
            key = cls.normalize_title(item.title)
            is_free_trial = cls.is_free_trial(item.title)
            if is_free_trial and key in paid_titles:
                logger.info(f"Skip free trial (paid version exists): {item.title}")
                continue
            if (key, is_free_trial) in seen:
                logger.info(f"Skip duplicate item: {item.title}")
                continue
            seen.add((key, is_free_trial))
            unique_items.append(item)
        return unique_items

    @classmethod
    def get_campaign_items(cls, url: str) -> Optional[BookwalkerCampaignSchema]:
        """
        キャンペーンページの商品情報を取得して一覧で返す
        """
        is_valid_url = cls.is_valid_url(url)
        if not is_valid_url:
            return None

        url = cls.regularize_url(url)
        if not url:
            return None

        page = cls.get_page_length(cls.get_page(url))
        campaign_title = ""
        campaign_items: list[BookwalkerItemSchema] = []
        periods: list[datetime] = []

        for i in range(1, page + 1):
            response = cls.get_page(f"{url}&page={i}")
            if response is None:
                return None

            soup = BeautifulSoup(response.text, "html.parser")
            if not campaign_title:
                campaign_title_tag = soup.select_one(
                    "h1.t-o-heading-single"
                ) or soup.find("h1")
                if campaign_title_tag is None:
                    logger.error("Campaign title not found.")
                    return None
                campaign_title = campaign_title_tag.get_text(strip=True)

            for campaign_item_card in soup.select("article.t-c-general-card"):
                period = cls._parse_period(campaign_item_card)
                if period is not None:
                    periods.append(period)

                bookwalker_item = cls._parse_item(campaign_item_card)
                if bookwalker_item is None:
                    continue
                # 商品名に含まれていたら無視するキーワードがあればスキップ
                if any(keyword in bookwalker_item.title for keyword in IGNORE_KEYWORDS):
                    continue
                campaign_items.append(bookwalker_item)

        campaign_items = cls.remove_duplicate_items(campaign_items)
        if len(campaign_items) == 0:
            print("No items found.")
            return None

        campaign = BookwalkerCampaignSchema(
            title=campaign_title,
            url=url,
            items=campaign_items,
            period=min(periods) if periods else None,
        )
        print(campaign)
        return campaign
