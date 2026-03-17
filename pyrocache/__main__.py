"""Allow running PyroCache with `python -m pyrocache`."""

import asyncio
from .server import main

if __name__ == "__main__":
    asyncio.run(main())
