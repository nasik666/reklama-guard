"""Instagram через официальный API Meta (Instagram Graph API, Business Discovery).

Business Discovery отдаёт публичные посты другого бизнес- или креатор-аккаунта по его username. Нужны:
  INSTAGRAM_USER_ID       id нашего профессионального Instagram-аккаунта
  INSTAGRAM_ACCESS_TOKEN  токен приложения Meta с доступом к Business Discovery (после проверки приложения Meta)
  INSTAGRAM_GRAPH_VERSION версия Graph API (по умолчанию v23.0 — проверьте актуальную в документации Meta)

Ограничения API: только бизнес- и креатор-аккаунты; аккаунты с возрастным ограничением не отдаются; Stories нет.
Без токена сборщик работает в демо-режиме (reklama/demo.py). Код проверен на подменённых ответах, не на живом API.
Документация: https://developers.facebook.com/docs/instagram-platform/instagram-api-with-facebook-login/business-discovery
"""

from __future__ import annotations

import os

import httpx

FIELDS = "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count"


def configured() -> bool:
    return bool(os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip() and os.getenv("INSTAGRAM_USER_ID", "").strip())


def fetch_business_media(client: httpx.Client, username: str, limit: int = 25) -> list[dict]:
    """Посты аккаунта username в формате постов ленты. Фото/обложка видео — в «photo_url» (качает сборщик)."""
    version = os.getenv("INSTAGRAM_GRAPH_VERSION", "v23.0")
    ig_user = os.environ["INSTAGRAM_USER_ID"]
    fields = f"business_discovery.username({username}){{username,name,media.limit({limit}){{{FIELDS}}}}}"
    r = client.get(f"https://graph.facebook.com/{version}/{ig_user}",
                   params={"fields": fields, "access_token": os.environ["INSTAGRAM_ACCESS_TOKEN"]})
    r.raise_for_status()
    bd = r.json().get("business_discovery") or {}
    rows = []
    for m in (bd.get("media") or {}).get("data", []):
        caption = (m.get("caption") or "").strip()
        is_video = m.get("media_type") == "VIDEO"
        rows.append({"id": f"ig-{username}-{m['id']}", "text": caption or "[медиа без подписи]", "source": "instagram",
                     "channel": username, "url": m.get("permalink"), "date": m.get("timestamp"),
                     "views": m.get("like_count"), "photo_url": m.get("thumbnail_url") if is_video else m.get("media_url"),
                     "media_url": m.get("media_url") if is_video else None})
    return rows
