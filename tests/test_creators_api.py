from unittest.mock import patch

from amazon_creatorsapi.errors import ItemsNotFoundError
from creatorsapi_python_sdk.models.item import Item
from creatorsapi_python_sdk.models.item_info import ItemInfo
from creatorsapi_python_sdk.models.money import Money
from creatorsapi_python_sdk.models.offer_listing_v2 import OfferListingV2
from creatorsapi_python_sdk.models.offer_price_v2 import OfferPriceV2
from creatorsapi_python_sdk.models.offers_v2 import OffersV2
from creatorsapi_python_sdk.models.search_result import SearchResult
from creatorsapi_python_sdk.models.single_string_valued_attribute import (
    SingleStringValuedAttribute,
)

from app.utils.creator_api_utils import AmazonApiUtils, select_best_item

FAKE_SEARCH_RESULT = SearchResult(
    items=[
        Item(
            asin="B0DUMMYASIN",
            detail_page_url="https://www.amazon.co.jp/dp/B0DUMMYASIN",
            item_info=ItemInfo(
                title=SingleStringValuedAttribute(
                    display_value="きもちわるいから君がすき 3巻 まんがタイムKRコミックス"
                )
            ),
            offers_v2=OffersV2(
                listings=[
                    OfferListingV2(
                        price=OfferPriceV2(money=Money(amount=550, currency="JPY"))
                    )
                ]
            ),
        )
    ]
)


def test_search_items():
    with patch("app.utils.creator_api_utils.AmazonCreatorsApi") as mock_api_cls:
        mock_api_cls.return_value.search_items.return_value = FAKE_SEARCH_RESULT
        amazon = AmazonApiUtils()
        keywords = " きもちわるいから君がすき　３巻 まんがタイムKRコミックス"
        response = amazon.search_items(keywords)

    assert response is not None
    assert response["items"][0].asin
    assert response["items"][0].offers_v2.listings[0].price.money.amount
    assert response["items"][0].item_info.title.display_value
    assert response["items"][0].detail_page_url


def _fake_item(asin: str, title: str) -> Item:
    return Item(
        asin=asin,
        item_info=ItemInfo(title=SingleStringValuedAttribute(display_value=title)),
    )


MADOKA_SEARCH_RESULT = [
    _fake_item(
        "B0191356NM", "魔法少女まどか☆マギカ[魔獣編]　１巻 (まんがタイムＫＲコミックス)"
    ),
    _fake_item("B00CA089HY", "魔法少女まどか☆マギカ　1巻 (まんがタイムＫＲコミックス)"),
    _fake_item(
        "B09K7G1BKM",
        "魔法少女まどか☆マギカ【新装完全版】　１巻 (まんがタイムＫＲコミックス)",
    ),
]


def test_select_best_item():
    # 1件目ではなく、商品名が一致するものを選ぶ
    item = select_best_item(MADOKA_SEARCH_RESULT, "魔法少女まどか☆マギカ　1巻")
    assert item.asin == "B00CA089HY"

    # 【新装完全版】などの版の違いも区別する
    item = select_best_item(
        MADOKA_SEARCH_RESULT, "魔法少女まどか☆マギカ【新装完全版】　１巻"
    )
    assert item.asin == "B09K7G1BKM"

    # 期間限定無料版は通常版と同じ商品として扱う
    item = select_best_item(
        MADOKA_SEARCH_RESULT, "【期間限定　無料お試し版】魔法少女まどか☆マギカ　1巻"
    )
    assert item.asin == "B00CA089HY"

    assert select_best_item([], "魔法少女まどか☆マギカ　1巻") is None


def test_find_kindle_item_retries_with_fewer_keywords():
    found = SearchResult(
        items=[
            _fake_item(
                "B07QD99K3H",
                "マギアレコードアンソロジーコミック　１巻 (まんがタイムＫＲコミックス)",
            )
        ]
    )
    with (
        patch("app.utils.creator_api_utils.AmazonCreatorsApi") as mock_api_cls,
        patch("app.utils.creator_api_utils.time.sleep"),
    ):
        mock_api_cls.return_value.search_items.side_effect = [
            ItemsNotFoundError("NoResults"),
            ItemsNotFoundError("NoResults"),
            found,
        ]
        amazon = AmazonApiUtils()
        item = amazon.find_kindle_item(
            bookwalker_title="マギアレコードアンソロジーコミック　１巻",
            search_title="マギアレコードアンソロジーコミック　１巻",
            company="芳文社",
            label="まんがタイムKRコミックス",
        )

    assert item.asin == "B07QD99K3H"
    keywords = [
        call.kwargs["keywords"]
        for call in mock_api_cls.return_value.search_items.call_args_list
    ]
    assert keywords == [
        "マギアレコードアンソロジーコミック　１巻 芳文社 まんがタイムKRコミックス",
        "マギアレコードアンソロジーコミック　１巻 芳文社",
        "マギアレコードアンソロジーコミック　１巻",
    ]


def test_find_kindle_item_not_found():
    with (
        patch("app.utils.creator_api_utils.AmazonCreatorsApi") as mock_api_cls,
        patch("app.utils.creator_api_utils.time.sleep"),
    ):
        mock_api_cls.return_value.search_items.side_effect = ItemsNotFoundError(
            "NoResults"
        )
        amazon = AmazonApiUtils()
        item = amazon.find_kindle_item(
            bookwalker_title="存在しない本", search_title="存在しない本"
        )
    assert item is None
