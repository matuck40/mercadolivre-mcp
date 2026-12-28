"""Each client method calls its own endpoint with the right path and query."""

from __future__ import annotations

import pytest

ITEM = "MLB000000001"


@pytest.mark.parametrize(
    ("call", "path", "query"),
    [
        (lambda c: c.get_account(), "/users/me", {}),
        (
            lambda c: c.search_items(status="paused", limit=5, offset=10),
            "/users/123/items/search",
            {"status": ["paused"], "limit": ["5"], "offset": ["10"]},
        ),
        (lambda c: c.get_item(ITEM), f"/items/{ITEM}", {}),
        (lambda c: c.get_item_description(ITEM), f"/items/{ITEM}/description", {}),
        (
            lambda c: c.get_item_visits(ITEM, days=7),
            f"/items/{ITEM}/visits/time_window",
            {"last": ["7"], "unit": ["day"]},
        ),
        (
            lambda c: c.search_questions(status="ANSWERED", limit=5, offset=0, item_id=ITEM),
            "/questions/search",
            {
                "seller_id": ["123"],
                "status": ["ANSWERED"],
                "api_version": ["4"],
                "limit": ["5"],
                "offset": ["0"],
                "item": [ITEM],
            },
        ),
        (lambda c: c.get_question(77), "/questions/77", {"api_version": ["4"]}),
        (
            lambda c: c.search_orders(since="2026-12-01T00:00:00.000-03:00", limit=50, offset=0),
            "/orders/search",
            {
                "seller": ["123"],
                "order.date_created.from": ["2026-12-01T00:00:00.000-03:00"],
                "sort": ["date_desc"],
                "limit": ["50"],
                "offset": ["0"],
            },
        ),
    ],
)
def test_read_method_calls_its_endpoint(client, fake_ml, call, path, query):
    fake_ml.route("GET", path, body={"ok": True})
    assert call(client) == {"ok": True}
    (req,) = fake_ml.requests
    assert (req.path, req.query) == (path, query)


def test_get_items_asks_for_at_most_twenty_ids_per_request(client, fake_ml):
    fake_ml.route(
        "GET",
        "/items",
        handler=lambda r: (200, [{"code": 200, "id": i} for i in r.query["ids"][0].split(",")]),
    )
    ids = [f"MLB{n}" for n in range(45)]
    assert [entry["id"] for entry in client.get_items(ids)] == ids
    assert [len(r.query["ids"][0].split(",")) for r in fake_ml.requests] == [20, 20, 5]


def test_item_id_cannot_change_the_path(client, fake_ml):
    fake_ml.route("GET", "/items/a%2F..%2Fb%3Fx", body={"ok": True})
    assert client.get_item("a/../b?x") == {"ok": True}
