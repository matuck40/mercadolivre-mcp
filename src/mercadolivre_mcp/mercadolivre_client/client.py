"""Mercado Livre API client: one method per endpoint, a URL guard and one 401 retry."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from ..config import Config
from ..errors import APIError, AuthError, ToolInputError
from .auth import TokenStore, access_token
from .http import request

_PATH_HINT = "Path must be a relative API path such as /items/MLB000000001"

# Ids per /items/bulk request: the limit of /items?ids=, which it replaced (now 410 Gone).
_MULTIGET_CHUNK = 20

PICTURE_UPLOAD_PATH = "/pictures/items/upload"


@dataclass(frozen=True)
class WriteRequest:
    """A write that was built but not sent, so a preview can show exactly what would go out."""

    method: str
    path: str
    body: dict

    def to_dict(self) -> dict:
        return {"method": self.method, "path": self.path, "body": self.body}


def _item_path(item_id: str) -> str:
    """Path of one item; quoted so an id can never point at another endpoint."""
    return f"/items/{quote(item_id, safe='')}"


class MLClient:
    def __init__(self, config: Config, store: TokenStore | None = None):
        self.config = config
        self.store = store if store is not None else TokenStore(config.secrets_dir)

    def _url(self, path: str) -> str:
        """Build the request URL; always ``api_base + path`` so the token stays on the API host."""
        if (
            not isinstance(path, str)
            or not path.startswith("/")
            or path.startswith("//")
            or "://" in path
            or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in path)
        ):
            raise ToolInputError(_PATH_HINT)
        return self.config.api_base + path

    def _send(self, method: str, path: str, **kwargs: Any) -> Any:
        url = self._url(path)
        shown = path.split("?", 1)[0]
        status, body = 0, None
        for attempt in range(2):
            token = access_token(self.config, self.store, force_refresh=attempt == 1)
            status, body = request(method, url, token=token, **kwargs)
            if status != 401:
                break
        else:
            raise AuthError(
                "Mercado Livre rejected the token (401). "
                "Run `mercadolivre-mcp auth url` to authorize again."
            )
        if status >= 300:
            raise APIError(method, shown, status, body)
        return body

    def get(self, path: str) -> Any:
        return self._send("GET", path)

    def send(self, request: WriteRequest) -> Any:
        """Send a built write, unchanged. The only way to PUT or POST JSON to the API."""
        return self._send(request.method, request.path, json_body=request.body)

    def upload_picture(self, data: bytes, filename: str, content_type: str) -> dict:
        boundary = secrets.token_hex(16)
        filename = filename.translate({ord('"'): "_", ord("\r"): "_", ord("\n"): "_"})
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        payload = head + data + f"\r\n--{boundary}--\r\n".encode()
        return self._send(
            "POST",
            PICTURE_UPLOAD_PATH,
            raw=payload,
            content_type=f"multipart/form-data; boundary={boundary}",
        )

    def user_id(self) -> int:
        stored = self.store.load().get("user_id")
        if stored is not None:
            return int(stored)
        return int(self.get_account()["id"])

    # Read endpoints. Each returns the API's JSON as is; the tools choose what to show.

    def get_account(self) -> dict:
        return self.get("/users/me")

    def search_items(self, *, status: str, limit: int, offset: int) -> dict:
        """Ids of the seller's items; ``get_items`` fetches the items themselves."""
        query = urlencode({"status": status, "limit": limit, "offset": offset})
        return self.get(f"/users/{self.user_id()}/items/search?{query}")

    def get_items(self, item_ids: list[str]) -> list[dict]:
        """One ``{"id", "status_code", "body"}`` entry per id, in chunks."""
        entries: list[dict] = []
        for start in range(0, len(item_ids), _MULTIGET_CHUNK):
            chunk = ",".join(item_ids[start : start + _MULTIGET_CHUNK])
            entries.extend(self.get(f"/items/bulk?ids={chunk}"))
        return entries

    def get_item(self, item_id: str) -> dict:
        return self.get(_item_path(item_id))

    def get_item_description(self, item_id: str) -> dict:
        return self.get(f"{_item_path(item_id)}/description")

    def get_item_visits(self, item_id: str, *, days: int) -> dict:
        return self.get(f"{_item_path(item_id)}/visits/time_window?last={days}&unit=day")

    def search_questions(
        self, *, status: str, limit: int, offset: int, item_id: str | None = None
    ) -> dict:
        params = {
            "seller_id": self.user_id(),
            "status": status,
            "api_version": 4,
            "limit": limit,
            "offset": offset,
        }
        if item_id:
            params["item"] = item_id
        return self.get(f"/questions/search?{urlencode(params)}")

    def get_question(self, question_id: int) -> dict:
        return self.get(f"/questions/{question_id}?api_version=4")

    def search_orders(self, *, since: str, limit: int, offset: int) -> dict:
        """Orders created from ``since`` (ISO 8601 with offset), newest first."""
        query = urlencode(
            {
                "seller": self.user_id(),
                "order.date_created.from": since,
                "sort": "date_desc",
                "limit": limit,
                "offset": offset,
            }
        )
        return self.get(f"/orders/search?{query}")

    # Write endpoints. These only build the request; ``send`` is what changes anything.

    def update_item_request(self, item_id: str, body: dict) -> WriteRequest:
        return WriteRequest("PUT", _item_path(item_id), body)

    def answer_question_request(self, question_id: int, text: str) -> WriteRequest:
        return WriteRequest("POST", "/answers", {"question_id": question_id, "text": text})
