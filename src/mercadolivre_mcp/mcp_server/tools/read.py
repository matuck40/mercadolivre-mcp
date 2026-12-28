"""Read-only tools: account, items, visits, questions, orders and raw GET."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from ...errors import APIError
from .tool import Tool

if TYPE_CHECKING:
    from ...mercadolivre_client.client import MLClient

READ_ONLY = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}


def _schema(properties: dict | None = None, required: list[str] | None = None) -> dict:
    schema: dict = {"type": "object", "properties": properties or {}}
    if required:
        schema["required"] = required
    schema["additionalProperties"] = False
    return schema


ITEM_ID_PROP = {
    "type": "string",
    "minLength": 1,
    "description": "Item id, for example MLB000000001.",
}


def _variation_summary(variation: dict) -> dict:
    combos = variation.get("attribute_combinations") or []
    return {
        "id": variation.get("id"),
        "combination": ", ".join(str(c.get("value_name")) for c in combos),
        "available_quantity": variation.get("available_quantity"),
        "sold_quantity": variation.get("sold_quantity"),
        "picture_ids": variation.get("picture_ids") or [],
        "seller_sku": next(
            (
                a.get("value_name")
                for a in variation.get("attributes") or []
                if a.get("id") == "SELLER_SKU"
            ),
            None,
        ),
    }


def summarize_item(item: dict) -> dict:
    """Reduce a raw item payload to the fields the tools expose."""
    return {
        "id": item.get("id"),
        "title": item.get("title"),
        "status": item.get("status"),
        "price": item.get("price"),
        "listing_type_id": item.get("listing_type_id"),
        "free_shipping": (item.get("shipping") or {}).get("free_shipping"),
        "available_quantity": item.get("available_quantity"),
        "sold_quantity": item.get("sold_quantity"),
        "permalink": item.get("permalink"),
        "category_id": item.get("category_id"),
        "picture_ids": [p.get("id") for p in item.get("pictures") or []],
        "video_id": item.get("video_id"),
        "health": item.get("health"),
        "variations": [_variation_summary(v) for v in item.get("variations") or []],
    }


def get_account(client: MLClient, args: dict) -> dict:
    me = client.get_account()
    reputation = me.get("seller_reputation") or {}
    return {
        "id": me.get("id"),
        "nickname": me.get("nickname"),
        "level_id": reputation.get("level_id"),
        "power_seller_status": reputation.get("power_seller_status"),
        "transactions": reputation.get("transactions"),
        "metrics": reputation.get("metrics"),
    }


def list_items(client: MLClient, args: dict) -> dict:
    status = args.get("status", "active")
    limit = args.get("limit", 20)
    offset = args.get("offset", 0)
    found = client.search_items(status=status, limit=limit, offset=offset)
    ids = found.get("results") or []
    total = (found.get("paging") or {}).get("total", len(ids))
    items = [summarize_item(e["body"]) for e in client.get_items(ids) if e.get("code") == 200]
    return {
        "items": items,
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + len(ids) < total,
    }


def get_item(client: MLClient, args: dict) -> dict:
    item_id = args["item_id"]
    item = client.get_item(item_id)
    result = summarize_item(item)
    result["attributes"] = [
        {"id": a.get("id"), "name": a.get("name"), "value_name": a.get("value_name")}
        for a in item.get("attributes") or []
    ]
    try:
        result["description"] = client.get_item_description(item_id).get("plain_text")
    except APIError:
        result["description"] = None
    return result


def get_item_visits(client: MLClient, args: dict) -> dict:
    item_id = args["item_id"]
    days = args.get("days", 30)
    data = client.get_item_visits(item_id, days=days)
    return {
        "item_id": item_id,
        "days": days,
        "total": data.get("total_visits"),
        "per_day": [
            {"date": str(r.get("date"))[:10], "visits": r.get("total")}
            for r in data.get("results") or []
        ],
    }


def orders_since(days: int, now: datetime | None = None) -> str:
    """Local midnight ``days`` ago, as ``YYYY-MM-DDT00:00:00.000+HH:MM``.

    The offset is the machine's local one (or the one carried by ``now``), never a
    hard-coded zone. A naive ``now`` is read as local time.
    """
    if now is None:
        now = datetime.now().astimezone()
    elif now.tzinfo is None:
        now = now.astimezone()
    start = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    minutes = round((start.utcoffset() or timedelta()).total_seconds() / 60)
    sign = "-" if minutes < 0 else "+"
    hours, rest = divmod(abs(minutes), 60)
    return f"{start:%Y-%m-%dT%H:%M:%S}.000{sign}{hours:02d}:{rest:02d}"


def list_questions(client: MLClient, args: dict) -> dict:
    limit = args.get("limit", 20)
    offset = args.get("offset", 0)
    data = client.search_questions(
        status=args.get("status", "UNANSWERED"),
        limit=limit,
        offset=offset,
        item_id=args.get("item_id"),
    )
    raw = data.get("questions") or []
    total = data.get("total", (data.get("paging") or {}).get("total", len(raw)))
    return {
        "questions": [
            {
                "id": q.get("id"),
                "item_id": q.get("item_id"),
                "date_created": q.get("date_created"),
                "text": q.get("text"),
                "status": q.get("status"),
                "answer": (q.get("answer") or {}).get("text"),
            }
            for q in raw
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + len(raw) < total,
    }


def list_orders(client: MLClient, args: dict) -> dict:
    days = args.get("days", 30)
    limit = args.get("limit", 50)
    offset = args.get("offset", 0)
    data = client.search_orders(since=orders_since(days), limit=limit, offset=offset)
    results = data.get("results") or []
    rows = []
    for order in results:
        for line in order.get("order_items") or []:
            item = line.get("item") or {}
            variation = ", ".join(
                str(a.get("value_name")) for a in item.get("variation_attributes") or []
            )
            rows.append(
                {
                    "order_id": order.get("id"),
                    "date_created": order.get("date_created"),
                    "status": order.get("status"),
                    "item_id": item.get("id"),
                    "title": item.get("title"),
                    "variation": variation,
                    "quantity": line.get("quantity"),
                    "unit_price": line.get("unit_price"),
                    "sale_fee": line.get("sale_fee"),
                    "total_amount": order.get("total_amount"),
                }
            )
    total = (data.get("paging") or {}).get("total", len(results))
    return {
        "days": days,
        "orders": rows,
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": offset + len(results) < total,
    }


def api_get(client: MLClient, args: dict) -> dict:
    path = args["path"]
    if not path.startswith("/"):
        path = "/" + path
    return {"path": path, "response": client.get(path)}


READ_TOOLS = [
    Tool(
        name="ml_get_account",
        title="Get seller account",
        description=(
            "Read-only. Return the authenticated seller's id, nickname, reputation level, "
            "power seller status, transaction counts and metrics."
        ),
        input_schema=_schema(),
        annotations=READ_ONLY,
        handler=get_account,
    ),
    Tool(
        name="ml_list_items",
        title="List items",
        description=(
            "Read-only. List the seller's items by status with a short summary of each "
            "(price, stock, sales, pictures, variations). Paginated with limit and offset."
        ),
        input_schema=_schema(
            {
                "status": {
                    "type": "string",
                    "enum": ["active", "paused", "closed"],
                    "default": "active",
                    "description": "Item status to list.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "default": 20,
                    "description": "Page size.",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 0,
                    "description": "Number of items to skip.",
                },
            }
        ),
        annotations=READ_ONLY,
        handler=list_items,
    ),
    Tool(
        name="ml_get_item",
        title="Get item",
        description=(
            "Read-only. Return one item with its summary, attributes and plain-text "
            "description (null when the item has no description)."
        ),
        input_schema=_schema({"item_id": ITEM_ID_PROP}, required=["item_id"]),
        annotations=READ_ONLY,
        handler=get_item,
    ),
    Tool(
        name="ml_get_item_visits",
        title="Get item visits",
        description="Read-only. Return daily visit counts for an item over the last N days.",
        input_schema=_schema(
            {
                "item_id": ITEM_ID_PROP,
                "days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 150,
                    "default": 30,
                    "description": "Number of days to look back.",
                },
            },
            required=["item_id"],
        ),
        annotations=READ_ONLY,
        handler=get_item_visits,
    ),
    Tool(
        name="ml_list_questions",
        title="List questions",
        description=(
            "Read-only. List buyer questions on the seller's items, filtered by status "
            "(UNANSWERED or ANSWERED) and optionally by item. Paginated with limit and offset."
        ),
        input_schema=_schema(
            {
                "status": {
                    "type": "string",
                    "enum": ["UNANSWERED", "ANSWERED"],
                    "default": "UNANSWERED",
                    "description": "Question status to list.",
                },
                "item_id": {**ITEM_ID_PROP, "description": "Only questions on this item."},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "default": 20,
                    "description": "Page size.",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 0,
                    "description": "Number of questions to skip.",
                },
            }
        ),
        annotations=READ_ONLY,
        handler=list_questions,
    ),
    Tool(
        name="ml_list_orders",
        title="List orders",
        description=(
            "Read-only. List the seller's orders from the last N days, newest first, one row "
            "per order item (price, quantity, sale fee). Paginated by order with limit and "
            "offset."
        ),
        input_schema=_schema(
            {
                "days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 365,
                    "default": 30,
                    "description": "Number of days to look back.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "default": 50,
                    "description": "Number of orders per page.",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 0,
                    "description": "Number of orders to skip.",
                },
            }
        ),
        annotations=READ_ONLY,
        handler=list_orders,
    ),
    Tool(
        name="ml_api_get",
        title="Raw API GET",
        description=(
            "Read-only. Send a GET request to a Mercado Livre API path and return the JSON "
            "response, for example /categories/MLB1234. Only paths on the API host are allowed."
        ),
        input_schema=_schema(
            {
                "path": {
                    "type": "string",
                    "minLength": 1,
                    "description": "API path with optional query, for example /categories/MLB1234.",
                }
            },
            required=["path"],
        ),
        annotations=READ_ONLY,
        handler=api_get,
    ),
]
