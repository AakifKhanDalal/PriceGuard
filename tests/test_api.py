def test_product_retailer_association_and_scan_flow(client):
    p_res = client.post("/api/products", json={
        "sku": "LAP-TEST-01",
        "name": "Laptop Test Edition",
        "brand": "AeroTech",
        "category": "Laptops",
        "map_price": 60000.0,
    })
    assert p_res.status_code == 201
    prod = p_res.json()

    r_res = client.post("/api/retailers", json={
        "name": "FixtureMart",
        "base_url": "https://fixturemart.example.com",
        "price_selector": ".product-price",
    })
    assert r_res.status_code == 201
    ret = r_res.json()

    assoc_res = client.post("/api/retailers/associations", json={
        "product_id": prod["id"],
        "retailer_id": ret["id"],
        "retailer_sku": "MM-LAP-001",
        "product_url": "https://fixturemart.example.com/p/MM-LAP-001",
        "fixture_file": "retailer_amazon_mock.html",
    })
    assert assoc_res.status_code == 201

    scan_res = client.post("/api/monitoring/run", json={"run_detection": True})
    assert scan_res.status_code == 200
    assert scan_res.json()["violations_detected"] == 1

    viol_res = client.get("/api/violations")
    violations = viol_res.json()
    assert len(violations) == 1
    assert violations[0]["price_difference"] == 3000.0
    assert violations[0]["violation_percentage"] == 5.0