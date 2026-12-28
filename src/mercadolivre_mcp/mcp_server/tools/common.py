"""Pieces shared by the read and write tools: input schemas and the item summary."""

from __future__ import annotations


def object_schema(properties: dict | None = None, required: list[str] | None = None) -> dict:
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
