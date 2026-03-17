"""Command dispatcher and handlers for PyroCache."""

from __future__ import annotations

import fnmatch
import json
from typing import TYPE_CHECKING, Any, Callable

from .bloom import BloomFilter
from .costing import cost_tracker
from .events import event_bus, EventType, EventSeverity
from .hotkeys import hot_key_detector
from .json_type import JSONStore
from .protocol import RESPSerializer as R

if TYPE_CHECKING:
    from .store import Store

# Module-level storage for bloom filters
_bloom_filters: dict[str, BloomFilter] = {}

# Module-level JSONStore instance for JSON.* commands
_json_store = JSONStore()


def handle_ping(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """PING [message] — return PONG or echo message."""
    if args:
        return R.bulk_string(args[0])
    return R.simple_string("PONG")


def handle_echo(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """ECHO message — echo the message back."""
    if not args:
        return R.error("wrong number of arguments for 'echo'")
    return R.bulk_string(args[0])


def handle_set(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """SET key value [EX seconds] [PX milliseconds] [EXAT timestamp]."""
    if len(args) < 2:
        return R.error("wrong number of arguments for 'set'")

    key, value = args[0], args[1]
    store.set(key, value)

    # Parse optional TTL arguments
    expiry = kwargs.get("expiry")
    if expiry:
        # Clear existing TTL when SET is called without EX/PX
        expiry.remove(key)

    i = 2
    while i < len(args):
        opt = args[i].upper()
        if opt == "EX" and i + 1 < len(args):
            ttl_s = int(args[i + 1])
            if ttl_s <= 0:
                return R.error("invalid expire time in 'set' command")
            if expiry:
                expiry.set_expiry(key, ttl_s * 1000)
            i += 2
        elif opt == "PX" and i + 1 < len(args):
            ttl_ms = int(args[i + 1])
            if ttl_ms <= 0:
                return R.error("invalid expire time in 'set' command")
            if expiry:
                expiry.set_expiry(key, ttl_ms)
            i += 2
        elif opt == "EXAT" and i + 1 < len(args):
            import time
            timestamp = int(args[i + 1])
            now = time.time()
            ttl_ms = int((timestamp - now) * 1000)
            if ttl_ms <= 0:
                return R.error("invalid expire time in 'set' command")
            if expiry:
                expiry.set_expiry(key, ttl_ms)
            i += 2
        else:
            i += 1

    # Log access for predictor
    access_logger = kwargs.get("access_logger")
    if access_logger:
        access_logger.log(key, "SET")

    return R.simple_string("OK")


def handle_get(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """GET key — return value or nil."""
    if not args:
        return R.error("wrong number of arguments for 'get'")

    key = args[0]

    # Check expiry (lazy deletion)
    expiry = kwargs.get("expiry")
    if expiry and expiry.check_and_delete(key):
        event_bus.emit(EventType.KEY_EXPIRED, f"Key expired (lazy): {key}",
                       severity=EventSeverity.INFO, key=key)
        return R.bulk_string(None)

    # Log access for predictor
    access_logger = kwargs.get("access_logger")
    if access_logger:
        access_logger.log(key, "GET")

    # Track hot keys
    hot_key_detector.record_access(key)

    # Track hit/miss stats
    stats = kwargs.get("stats")
    value = store.get(key)
    if stats:
        if value is not None:
            stats["hits"] += 1
        else:
            stats["misses"] += 1

    return R.bulk_string(value)


def handle_del(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """DEL key [key ...] — return count of deleted keys."""
    if not args:
        return R.error("wrong number of arguments for 'del'")

    count = 0
    expiry = kwargs.get("expiry")
    lru = kwargs.get("lru")
    for key in args:
        if store.delete(key):
            count += 1
            if expiry:
                expiry.remove(key)
            if lru:
                lru.remove_from_order(key)
    return R.integer(count)


def handle_exists(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """EXISTS key — return 1 if key exists, 0 otherwise."""
    if not args:
        return R.error("wrong number of arguments for 'exists'")

    # Check expiry first
    expiry = kwargs.get("expiry")
    if expiry and expiry.check_and_delete(args[0]):
        return R.integer(0)

    return R.integer(1 if store.exists(args[0]) else 0)


def handle_keys(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """KEYS [pattern] — return matching keys."""
    pattern = args[0] if args else "*"
    all_keys = store.keys()
    if pattern == "*":
        matched = all_keys
    else:
        matched = [k for k in all_keys if fnmatch.fnmatch(k, pattern)]
    return R.array([R.bulk_string(k) for k in matched])


def handle_flushall(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """FLUSHALL — wipe all keys."""
    store.flush()
    return R.simple_string("OK")


def handle_command(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """COMMAND — redis-cli sends this on connect."""
    return R.simple_string("OK")


def handle_ttl(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """TTL key — seconds remaining, -1 no TTL, -2 missing."""
    if not args:
        return R.error("wrong number of arguments for 'ttl'")
    expiry = kwargs.get("expiry")
    if not store.exists(args[0]):
        return R.integer(-2)
    if expiry:
        ms = expiry.get_ttl_ms(args[0])
        if ms == -2:
            store.delete(args[0])
            return R.integer(-2)
        if ms == -1:
            return R.integer(-1)
        return R.integer(max(ms // 1000, 0))
    return R.integer(-1)


def handle_pttl(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """PTTL key — milliseconds remaining."""
    if not args:
        return R.error("wrong number of arguments for 'pttl'")
    expiry = kwargs.get("expiry")
    if not store.exists(args[0]):
        return R.integer(-2)
    if expiry:
        ms = expiry.get_ttl_ms(args[0])
        if ms == -2:
            store.delete(args[0])
            return R.integer(-2)
        return R.integer(ms)
    return R.integer(-1)


def handle_persist(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """PERSIST key — remove TTL from key."""
    if not args:
        return R.error("wrong number of arguments for 'persist'")
    expiry = kwargs.get("expiry")
    if not store.exists(args[0]):
        return R.integer(0)
    if expiry:
        had_ttl = expiry.get_ttl_ms(args[0]) >= 0
        if had_ttl:
            expiry.remove(args[0])
            return R.integer(1)
    return R.integer(0)


def handle_expire(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """EXPIRE key seconds — set TTL on key."""
    if len(args) < 2:
        return R.error("wrong number of arguments for 'expire'")
    if not store.exists(args[0]):
        return R.integer(0)
    ttl_s = int(args[1])
    if ttl_s <= 0:
        return R.error("invalid expire time in 'expire' command")
    expiry = kwargs.get("expiry")
    if expiry:
        expiry.set_expiry(args[0], ttl_s * 1000)
    return R.integer(1)


def handle_pexpire(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """PEXPIRE key milliseconds — set TTL on key in ms."""
    if len(args) < 2:
        return R.error("wrong number of arguments for 'pexpire'")
    if not store.exists(args[0]):
        return R.integer(0)
    ttl_ms = int(args[1])
    if ttl_ms <= 0:
        return R.error("invalid expire time in 'pexpire' command")
    # Clamp very large values
    max_ttl = 2**53
    ttl_ms = min(ttl_ms, max_ttl)
    expiry = kwargs.get("expiry")
    if expiry:
        expiry.set_expiry(args[0], ttl_ms)
    return R.integer(1)


def handle_auth(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """AUTH password — authenticate client."""
    auth_manager = kwargs.get("auth_manager")
    client_state = kwargs.get("client_state")

    if not args:
        return R.error("wrong number of arguments for 'auth'")

    if auth_manager is None or not auth_manager.required:
        if client_state:
            client_state["authenticated"] = True
        return R.simple_string("OK")

    if auth_manager.verify(args[0]):
        if client_state:
            client_state["authenticated"] = True
        return R.simple_string("OK")
    return R.error("WRONGPASS invalid username-password pair")


def handle_quit(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """QUIT — close connection."""
    return R.simple_string("OK")


def handle_info(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """INFO — return server stats including all subsystem metrics."""
    stats = kwargs.get("stats", {})
    hits = stats.get("hits", 0)
    misses = stats.get("misses", 0)
    total = hits + misses
    hit_rate = hits / total if total > 0 else 0.0
    evictions = stats.get("evictions", 0)
    prewarmed = stats.get("prewarmed", 0)
    baseline_miss = stats.get("baseline_miss_rate", 0.0)
    current_miss = misses / total if total > 0 else 0.0

    # Gather subsystem stats
    cost_stats = cost_tracker.stats()
    hk_stats = hot_key_detector.stats()

    info_str = (
        f"pyrocache_version:2.0\r\n"
        f"keys:{store.size()}\r\n"
        f"hits:{hits}\r\n"
        f"misses:{misses}\r\n"
        f"hit_rate:{hit_rate:.2%}\r\n"
        f"evictions:{evictions}\r\n"
        f"prewarmed:{prewarmed}\r\n"
        f"miss_rate_before_ai:{baseline_miss:.2%}\r\n"
        f"miss_rate_after_ai:{current_miss:.2%}\r\n"
        f"coalesced_requests:{stats.get('coalesced_requests', 0)}\r\n"
        f"stampede_prevented:{stats.get('stampede_prevented', 0)}\r\n"
        f"stale_serves:{stats.get('stale_serves', 0)}\r\n"
        f"stale_error_serves:{stats.get('stale_error_serves', 0)}\r\n"
        f"hot_keys_active:{hk_stats.get('hot_keys_active', 0)}\r\n"
        f"avoided_calls:{cost_stats.get('avoided_calls', 0)}\r\n"
        f"latency_saved_ms:{cost_stats.get('latency_saved_ms', 0)}\r\n"
        f"estimated_cost_saved_usd:{cost_stats.get('estimated_cost_saved_usd', 0)}\r\n"
        f"semantic_hits:{stats.get('semantic_hits', 0)}\r\n"
    )
    return R.bulk_string(info_str)


def handle_getset(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """GETSET key value — set key and return old value."""
    if len(args) < 2:
        return R.error("wrong number of arguments for 'getset'")
    old = store.get(args[0])
    store.set(args[0], args[1])
    return R.bulk_string(old)


def handle_bf_add(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """BF.ADD filter_name item — add item to named bloom filter."""
    if len(args) < 2:
        return R.error("wrong number of arguments for 'bf.add'")
    name, item = args[0], args[1]
    if name not in _bloom_filters:
        _bloom_filters[name] = BloomFilter()
    _bloom_filters[name].add(item)
    return R.integer(1)


def handle_bf_exists(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """BF.EXISTS filter_name item — check if item might exist in bloom filter."""
    if len(args) < 2:
        return R.error("wrong number of arguments for 'bf.exists'")
    name, item = args[0], args[1]
    if name not in _bloom_filters:
        return R.integer(0)
    return R.integer(1 if _bloom_filters[name].exists(item) else 0)


def handle_json_set(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """JSON.SET key path value — store a JSON document at key/path."""
    if len(args) < 3:
        return R.error("wrong number of arguments for 'json.set'")
    key, path, raw_value = args[0], args[1], args[2]
    try:
        value = json.loads(raw_value)
    except json.JSONDecodeError:
        return R.error("invalid JSON value")
    if _json_store.set(key, path, value):
        return R.simple_string("OK")
    return R.error("could not set value at path")


def handle_json_get(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """JSON.GET key [path] — return JSON value at key/path."""
    if not args:
        return R.error("wrong number of arguments for 'json.get'")
    key = args[0]
    path = args[1] if len(args) > 1 else "$"
    result = _json_store.get(key, path)
    if result is None:
        return R.bulk_string(None)
    return R.bulk_string(json.dumps(result))


def handle_json_del(store: "Store", args: list[str], **kwargs: Any) -> bytes:
    """JSON.DEL key [path] — delete JSON document or sub-path."""
    if not args:
        return R.error("wrong number of arguments for 'json.del'")
    key = args[0]
    path = args[1] if len(args) > 1 else "$"
    deleted = _json_store.delete(key, path)
    return R.integer(1 if deleted else 0)


# Command registry
COMMANDS: dict[str, Callable] = {
    "PING": handle_ping,
    "ECHO": handle_echo,
    "SET": handle_set,
    "GET": handle_get,
    "DEL": handle_del,
    "EXISTS": handle_exists,
    "KEYS": handle_keys,
    "FLUSHALL": handle_flushall,
    "COMMAND": handle_command,
    "TTL": handle_ttl,
    "PTTL": handle_pttl,
    "PERSIST": handle_persist,
    "EXPIRE": handle_expire,
    "PEXPIRE": handle_pexpire,
    "AUTH": handle_auth,
    "QUIT": handle_quit,
    "INFO": handle_info,
    "GETSET": handle_getset,
    "BF.ADD": handle_bf_add,
    "BF.EXISTS": handle_bf_exists,
}

# Commands that modify state (for AOF logging)
WRITE_COMMANDS = {"SET", "DEL", "EXPIRE", "PEXPIRE", "PERSIST", "FLUSHALL", "GETSET", "BF.ADD"}


def dispatch(store: "Store", raw_command: list[str], **kwargs: Any) -> bytes:
    """Dispatch a parsed command to the appropriate handler.

    Returns RESP-encoded response bytes.
    """
    if not raw_command:
        return R.error("empty command")

    name = raw_command[0].upper()
    args = raw_command[1:]

    # Auth check
    client_state = kwargs.get("client_state")
    auth_manager = kwargs.get("auth_manager")
    if client_state and not client_state.get("authenticated", True) and name != "AUTH":
        return R.error("NOAUTH Authentication required")

    handler = COMMANDS.get(name)
    if handler is None:
        return R.error(f"unknown command '{name}'")

    try:
        response = handler(store, args, **kwargs)

        # AOF logging for write commands
        aof = kwargs.get("aof")
        if aof and name in WRITE_COMMANDS:
            aof.log([name] + args)

        return response
    except Exception as e:
        return R.error(str(e))
