"""MemoryAgent: Redis session memory with in-memory fallback when Redis is unavailable."""
import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional

from config import settings

logger = logging.getLogger(__name__)

SESSION_TTL = 3600 * 24
MAX_MESSAGES_IN_CONTEXT = 20

# In-memory fallback store (used when Redis is not available)
_memory_store: dict[str, list] = defaultdict(list)
_profile_store: dict[str, dict] = {}
_meta_store: dict[str, dict] = {}
_cache_store: dict[str, Any] = {}


class MemoryAgent:
    """
    Manages conversation memory.
    Uses Redis when available, falls back to in-process memory automatically.
    """

    def __init__(self) -> None:
        self._redis = None
        self._redis_available: Optional[bool] = None

    async def _get_redis(self):
        if self._redis_available is False:
            return None
        try:
            import redis.asyncio as aioredis
            if self._redis is None:
                client = await aioredis.from_url(
                    settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=2,
                )
                await client.ping()
                self._redis = client
            self._redis_available = True
            return self._redis
        except Exception:
            self._redis_available = False
            if self._redis:
                try:
                    await self._redis.aclose()
                except Exception:
                    pass
                self._redis = None
            logger.debug("Redis unavailable — using in-memory store")
            return None

    # ------------------------------------------------------------------
    # Session memory
    # ------------------------------------------------------------------

    async def save_message(self, session_id: str, role: str, content: str, metadata: Optional[dict] = None) -> None:
        message = {
            "role": role,
            "content": content,
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": metadata or {},
        }
        redis = await self._get_redis()
        if redis:
            try:
                key = f"session:{session_id}:messages"
                await redis.rpush(key, json.dumps(message))
                await redis.expire(key, SESSION_TTL)
                return
            except Exception:
                pass
        _memory_store[f"{session_id}:messages"].append(message)

    async def get_messages(self, session_id: str, last_n: int = MAX_MESSAGES_IN_CONTEXT) -> list[dict[str, Any]]:
        redis = await self._get_redis()
        if redis:
            try:
                key = f"session:{session_id}:messages"
                raw_messages = await redis.lrange(key, -last_n, -1)
                result = []
                for raw in raw_messages:
                    try:
                        msg = json.loads(raw)
                        result.append({"role": msg["role"], "content": msg["content"]})
                    except Exception:
                        pass
                return result
            except Exception:
                pass
        msgs = _memory_store.get(f"{session_id}:messages", [])
        return [{"role": m["role"], "content": m["content"]} for m in msgs[-last_n:]]

    async def save_profile(self, session_id: str, profile: dict[str, Any]) -> None:
        redis = await self._get_redis()
        if redis:
            try:
                await redis.set(f"session:{session_id}:profile", json.dumps(profile), ex=SESSION_TTL)
                return
            except Exception:
                pass
        _profile_store[session_id] = profile

    async def get_profile(self, session_id: str) -> Optional[dict[str, Any]]:
        redis = await self._get_redis()
        if redis:
            try:
                raw = await redis.get(f"session:{session_id}:profile")
                if raw:
                    return json.loads(raw)
            except Exception:
                pass
        return _profile_store.get(session_id)

    async def update_profile(self, session_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        profile = await self.get_profile(session_id) or {}
        profile.update(updates)
        await self.save_profile(session_id, profile)
        return profile

    async def clear_session(self, session_id: str) -> None:
        redis = await self._get_redis()
        if redis:
            try:
                keys = [f"session:{session_id}:messages", f"session:{session_id}:profile", f"session:{session_id}:meta"]
                await redis.delete(*keys)
            except Exception:
                pass
        _memory_store.pop(f"{session_id}:messages", None)
        _profile_store.pop(session_id, None)
        _meta_store.pop(session_id, None)

    async def get_or_create_session(self, session_id: Optional[str] = None) -> str:
        return session_id or str(uuid.uuid4())

    async def save_session_meta(self, session_id: str, meta: dict[str, Any]) -> None:
        redis = await self._get_redis()
        if redis:
            try:
                key = f"session:{session_id}:meta"
                existing_raw = await redis.get(key)
                existing = json.loads(existing_raw) if existing_raw else {}
                existing.update(meta)
                await redis.set(key, json.dumps(existing), ex=SESSION_TTL)
                return
            except Exception:
                pass
        existing = _meta_store.get(session_id, {})
        existing.update(meta)
        _meta_store[session_id] = existing

    async def get_session_meta(self, session_id: str) -> dict[str, Any]:
        redis = await self._get_redis()
        if redis:
            try:
                raw = await redis.get(f"session:{session_id}:meta")
                if raw:
                    return json.loads(raw)
            except Exception:
                pass
        return _meta_store.get(session_id, {})

    async def cache_visa_result(self, cache_key: str, result: Any, ttl: int = 3600) -> None:
        redis = await self._get_redis()
        if redis:
            try:
                await redis.set(f"visa_cache:{cache_key}", json.dumps(result, default=str), ex=ttl)
                return
            except Exception:
                pass
        _cache_store[f"visa_cache:{cache_key}"] = result

    async def get_cached_visa_result(self, cache_key: str) -> Optional[Any]:
        redis = await self._get_redis()
        if redis:
            try:
                raw = await redis.get(f"visa_cache:{cache_key}")
                if raw:
                    return json.loads(raw)
            except Exception:
                pass
        return _cache_store.get(f"visa_cache:{cache_key}")

    async def close(self) -> None:
        if self._redis:
            try:
                await self._redis.aclose()
            except Exception:
                pass
            self._redis = None
