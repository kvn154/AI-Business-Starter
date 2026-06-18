from bs4 import BeautifulSoup

from ai_business_starter.sources.sourcing import _price_range_from_nearby_text


def test_price_range_from_nearby_text():
    soup = BeautifulSoup("<div><a href='/p'>Lunch Box Supplier</a><span>US $1.20 - $2.40 / piece</span></div>", "html.parser")

    low, high = _price_range_from_nearby_text(soup.find("a"))

    assert low == 1.2
    assert high == 2.4
