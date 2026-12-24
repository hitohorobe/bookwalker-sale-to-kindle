import difflib
import os
import re
import time
from logging import getLogger
from typing import Optional

from amazon_creatorsapi import AmazonCreatorsApi, Country
from amazon_creatorsapi.errors import ItemsNotFoundError
from dotenv import load_dotenv

from app.utils.scraping_utils import BookwalkerScraping

load_dotenv()


ID = os.environ["AMAZON_CREATOR_API_ID"]
SECRET = os.environ["AMAZON_CREATOR_API_SECRET"]
VERSION = os.environ["AMAZON_CREATOR_API_VERSION"]
TAG = os.environ["AMAZON_TAG"]
COUNTRY = Country.JP

KINDLE_BROWSE_NODE_ID = "2250738051"

# 検索結果が0件のときに再検索するまでの待ち時間(秒)
RETRY_WAIT_SECONDS = 1

# Amazonの商品名の末尾に付くレーベル名 例: "(まんがタイムＫＲコミックス)"
AMAZON_LABEL_SUFFIX_PATTERN = re.compile(r"\s*[(（][^()（）]*[)）]\s*$")

logger = getLogger(__name__)


def normalize_amazon_title(title: str) -> str:
    """
    Amazonの商品名を、Bookwalkerの商品名と比較できるように正規化する
    """
    title = AMAZON_LABEL_SUFFIX_PATTERN.sub("", title)
    return BookwalkerScraping.normalize_title(title)


def select_best_item(items: list, bookwalker_title: str):
    """
    検索結果の中から、Bookwalkerの商品名に最も近い商品を選ぶ
    - 商品名が正規化後に一致するものがあればそれを返す
    - 無ければ最も似ている商品を返す(同じ程度なら検索結果の順位が高いもの)
    """
    target = BookwalkerScraping.normalize_title(bookwalker_title)
    best_item = None
    best_ratio = -1.0
    for item in items:
        try:
            amazon_title = item.item_info.title.display_value
        except AttributeError:
            continue
        if not amazon_title:
            continue
        candidate = normalize_amazon_title(amazon_title)
        if candidate == target:
            return item
        ratio = difflib.SequenceMatcher(None, candidate, target).ratio()
        if ratio > best_ratio:
            best_item = item
            best_ratio = ratio
    return best_item


class AmazonApiUtils:
    def __init__(self):
        self.api = AmazonCreatorsApi(
            credential_id=ID,
            credential_secret=SECRET,
            version=VERSION,
            tag=TAG,
            country=COUNTRY,
        )

    def search_items(self, keywords: str, item_count: int = 10):
        response = self.api.search_items(
            item_count=item_count,
            keywords=keywords,
            browse_node_id=KINDLE_BROWSE_NODE_ID,
        )
        # レスポンスを辞書型に変換
        response_json = response.__dict__
        return response_json

    def find_kindle_item(
        self,
        bookwalker_title: str,
        search_title: str,
        company: str = "",
        label: str = "",
    ):
        """
        Bookwalkerの商品に対応するKindle版の商品を探す
        - 検索結果が0件のときは、キーワードを減らして再検索する
          (商品名+出版社+レーベル → 商品名+出版社 → 商品名)
        - 検索結果からは、Bookwalkerの商品名に最も近いものを選ぶ
        """
        keywords_list = [
            " ".join(k for k in (search_title, company, label) if k),
            " ".join(k for k in (search_title, company) if k),
            search_title,
        ]
        # 同じキーワードで再検索しない
        keywords_list = list(dict.fromkeys(keywords_list))
        for i, keywords in enumerate(keywords_list):
            if i > 0:
                time.sleep(RETRY_WAIT_SECONDS)
            try:
                response = self.search_items(keywords=keywords)
            except ItemsNotFoundError:
                logger.info(f"No results: {keywords}")
                continue
            item = select_best_item(response.get("items") or [], bookwalker_title)
            if item is not None:
                return item
        return None
