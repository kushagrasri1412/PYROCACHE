"""asyncio TCP server — entry point for PyroCache."""

from __future__ import annotations

import asyncio
import os
import signal
import sys

from .auth import AuthManager
from .config import ServerConfig
from .events import event_bus, EventType, EventSeverity
from .hotkeys import hot_key_detector
from .logger import server_log as log
from .commands import WRITE_COMMANDS, dispatch
from .eviction import LRUCache
from .expiry import ExpiryManager
from .persistence import AOFPersistence
from .predictor import AIPredictor, AccessLogger
from .prefetcher import Prefetcher
from .protocol import RESPParser, RESPSerializer as R
from .pubsub import PubSubManager
from .store import Store

# Global subsystems
store = Store()
expiry = ExpiryManager(store)
lru = LRUCache(store, max_keys=int(os.environ.get("PYROCACHE_MAX_KEYS", "1000")))
auth = AuthManager()
aof_path = os.environ.get("PYROCACHE_AOF_PATH", "pyrocache.aof")
aof = AOFPersistence(filepath=aof_path)
pubsub = PubSubManager()
access_logger = AccessLogger()
predictor = AIPredictor()

# Stats tracking
stats: dict = {
    "hits": 0,
    "misses": 0,
    "evictions": 0,
    "prewarmed": 0,
    "baseline_miss_rate": 0.0,
    "coalesced_requests": 0,
    "stampede_prevented": 0,
    "stale_serves": 0,
    "stale_error_serves": 0,
    "semantic_hits": 0,
}

prefetcher = Prefetcher(store, lru, expiry, predictor, access_logger, stats)


async def handle_subscribe(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    channels: list[str],
) -> None:
    """Handle SUBSCRIBE mode — client blocks waiting for messages."""
    queues: dict[str, asyncio.Queue] = {}
    for ch in channels:
        if ch not in queues:
            queues[ch] = pubsub.subscribe(ch)
            # Send subscription confirmation
            confirm = R.array([
                R.bulk_string("subscribe"),
                R.bulk_string(ch),
                R.integer(len(queues)),
            ])
            writer.write(confirm)
            await writer.drain()

    try:
        while True:
            for ch, q in list(queues.items()):
                try:
                    msg = q.get_nowait()
                    response = R.array([
                        R.bulk_string("message"),
                        R.bulk_string(ch),
                        R.bulk_string(msg),
                    ])
                    writer.write(response)
                    await writer.drain()
                except asyncio.QueueEmpty:
                    pass
            await asyncio.sleep(0.01)
    except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
        pass
    finally:
        pubsub.unsubscribe_all(queues)


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Handle a single client connection."""
    parser = RESPParser()
    client_state = {"authenticated": not auth.required}

    try:
        while True:
            data = await reader.read(4096)
            if not data:
                break  # client disconnected

            parser.feed(data)
            while True:
                cmd = parser.get_command()
                if cmd is None:
                    break

                if not cmd:
                    continue

                name = cmd[0].upper()

                # Handle SUBSCRIBE specially — enters subscriber mode
                if name == "SUBSCRIBE":
                    if len(cmd) < 2:
                        writer.write(R.error("wrong number of arguments for 'subscribe'"))
                        await writer.drain()
                        continue
                    await handle_subscribe(reader, writer, cmd[1:])
                    return  # Connection handed off to subscriber mode

                # Handle PUBLISH specially — needs pubsub reference
                if name == "PUBLISH":
                    if not client_state.get("authenticated", True):
                        writer.write(R.error("NOAUTH Authentication required"))
                        await writer.drain()
                        continue
                    if len(cmd) < 3:
                        writer.write(R.error("wrong number of arguments for 'publish'"))
                        await writer.drain()
                        continue
                    count = pubsub.publish(cmd[1], cmd[2])
                    writer.write(R.integer(count))
                    await writer.drain()
                    continue

                # Handle QUIT
                if name == "QUIT":
                    writer.write(R.simple_string("OK"))
                    await writer.drain()
                    return

                # Use LRU-aware set for SET commands
                kwargs = {
                    "expiry": expiry,
                    "lru": lru,
                    "auth_manager": auth,
                    "client_state": client_state,
                    "aof": aof,
                    "access_logger": access_logger,
                    "stats": stats,
                }

                # For SET commands, use LRU cache
                if name == "SET" and len(cmd) >= 3:
                    # Check auth first
                    if not client_state.get("authenticated", True):
                        writer.write(R.error("NOAUTH Authentication required"))
                        await writer.drain()
                        continue
                    evicted = lru.set(cmd[1], cmd[2])
                    if evicted:
                        expiry.remove(evicted)
                        stats["evictions"] += 1
                        event_bus.emit(
                            EventType.KEY_EVICTED,
                            f"LRU evicted: {evicted}",
                            severity=EventSeverity.WARN,
                            key=evicted,
                        )
                    # Still need to handle EX/PX options via dispatch
                    response = dispatch(store, cmd, **kwargs)
                else:
                    response = dispatch(store, cmd, **kwargs)

                writer.write(response)
                await writer.drain()

    except (ConnectionResetError, BrokenPipeError):
        pass
    except UnicodeDecodeError:
        try:
            writer.write(R.error("invalid encoding"))
            await writer.drain()
        except Exception:
            pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def expiry_sweep_task() -> None:
    """Background task: sweep expired keys every second."""
    while True:
        count = expiry.active_sweep()
        if count > 0:
            event_bus.emit(
                EventType.KEY_EXPIRED,
                f"Active sweep expired {count} key(s)",
                severity=EventSeverity.INFO,
                details={"count": count},
            )
        await asyncio.sleep(1)


async def hotkey_cleanup_task() -> None:
    """Background task: clean up stale hot key tracking every 5 minutes."""
    while True:
        await asyncio.sleep(300)
        hot_key_detector.cleanup(max_age_secs=600)


async def start_server(host: str = "127.0.0.1", port: int = 6380) -> asyncio.Server:
    """Start the PyroCache server."""
    # Replay AOF on startup
    replayed = aof.replay(store, expiry)
    if replayed > 0:
        log.info("Replayed %d commands from AOF", replayed)

    server = await asyncio.start_server(handle_client, host, port)
    log.info("Listening on %s:%d", host, port)

    # Start background tasks
    asyncio.create_task(expiry_sweep_task())
    asyncio.create_task(prefetcher.run())
    asyncio.create_task(hotkey_cleanup_task())

    return server


async def main() -> None:
    """Main entry point."""
    host = os.environ.get("PYROCACHE_HOST", "127.0.0.1")
    port = int(os.environ.get("PYROCACHE_PORT", "6380"))

    server = await start_server(host, port)

    # Handle shutdown
    stop = asyncio.Event()
    loop = asyncio.get_event_loop()

    def _signal_handler() -> None:
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            pass  # Windows

    async with server:
        await stop.wait()

    log.info("Shutting down")
    aof.close()


if __name__ == "__main__":
    asyncio.run(main())
