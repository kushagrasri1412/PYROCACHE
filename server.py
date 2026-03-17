"""PyroCache server entry point."""

import asyncio
from pyrocache.server import main

if __name__ == "__main__":
    asyncio.run(main())
