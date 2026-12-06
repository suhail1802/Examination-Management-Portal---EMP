
import json
import time

import redis

from config import Config

_client = None
_redis_ok = None          # None = unknown, True/False after the first attempt
_last_check = 0.0
_local = {}               # key -> (expires_at, json string)  (fallback only)

STATS = {"hits": 0, "misses": 0}


def _get_client():
    """Return a live Redis client, re-checking a dead server at most every 10s."""
    global _client, _redis_ok, _last_check
    now = time.time()
    if _redis_ok is False and now - _last_check < 10:
        return None
    if _client is None:
        _client = redis.Redis.from_url(Config.REDIS_URL, socket_connect_timeout=0.5,
                                       socket_timeout=0.5, decode_responses=True)
    if _redis_ok is None or _redis_ok is False:
        try:
            _client.ping()
            _redis_ok = True
        except redis.RedisError:
            _redis_ok = False
            _last_check = now
            return None
    return _client


def backend_name():
    return "redis" if _get_client() is not None else "memory-fallback"


def reset_client(url=None):
    """Used by tests to point the cache at a different Redis (or force the fallback)."""
    global _client, _redis_ok, _last_check
    if url:
        Config.REDIS_URL = url
    _client, _redis_ok, _last_check = None, None, 0.0
    _local.clear()


def _key(name):
    return Config.CACHE_PREFIX + name


def get_or_set(name, ttl, loader):
    """Return (value, hit). `loader` is only called on a miss."""
    key = _key(name)
    client = _get_client()
    if client is not None:
        try:
            raw = client.get(key)
            if raw is not None:
                STATS["hits"] += 1
                return json.loads(raw), True
        except redis.RedisError:
            client = None
    else:
        entry = _local.get(key)
        if entry and entry[0] > time.time():
            STATS["hits"] += 1
            return json.loads(entry[1]), True
    STATS["misses"] += 1
    value = loader()
    payload = json.dumps(value, default=str)
    if client is not None:
        try:
            client.set(key, payload, ex=ttl)
            return value, False
        except redis.RedisError:
            pass
    _local[key] = (time.time() + ttl, payload)
    return value, False


def delete(*names):
    client = _get_client()
    keys = [_key(n) for n in names]
    if client is not None:
        try:
            if keys:
                client.delete(*keys)
        except redis.RedisError:
            pass
    for key in keys:
        _local.pop(key, None)


def delete_prefix(prefix):
    pattern = _key(prefix) + "*"
    client = _get_client()
    if client is not None:
        try:
            for key in client.scan_iter(match=pattern, count=200):
                client.delete(key)
        except redis.RedisError:
            pass
    for key in [k for k in _local if k.startswith(_key(prefix))]:
        _local.pop(key, None)


# ---- semantic invalidation helpers (used by routes) --------------------------
def invalidate_exam_lists():
    delete_prefix("exams:list:")


def invalidate_exam(exam_id):
    delete(f"exam:{exam_id}", f"exam:{exam_id}:slots", f"exam:{exam_id}:rubrics")
    invalidate_exam_lists()


def invalidate_schedule(exam_id):
    delete(f"exam:{exam_id}:slots")


def invalidate_rubrics(exam_id):
    delete(f"exam:{exam_id}:rubrics", f"exam:{exam_id}")


def invalidate_all():
    delete_prefix("")
