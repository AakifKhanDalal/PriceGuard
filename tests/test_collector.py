from decimal import Decimal
from app.engines.collector import PriceCollectorEngine


def test_regex_price_parsing():
    assert PriceCollectorEngine.parse_price_value("₹57,000.00") == Decimal("57000.00")
    assert PriceCollectorEngine.parse_price_value("Rs. 12,749") == Decimal("12749.00")
    assert PriceCollectorEngine.parse_price_value("Invalid / Out of Stock") is None
    assert PriceCollectorEngine.parse_price_value("₹0.00") is None


def test_beautifulsoup_fixture_parsing():
    html = """
    <div data-retailer-sku="SKU-99">
      <h1 class="product-title">Pro Monitor 27</h1>
      <span class="product-price">₹24,500.00</span>
      <span class="stock-status">In Stock</span>
    </div>
    """
    collector = PriceCollectorEngine()
    title, price, raw, avail = collector.parse_html(html, retailer_sku="SKU-99")
    assert title == "Pro Monitor 27"
    assert price == Decimal("24500.00")
    assert avail == "In Stock"