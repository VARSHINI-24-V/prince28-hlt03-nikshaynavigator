import asyncio

from sqlalchemy import text

from nikshaynavigator.config import get_settings
from nikshaynavigator.db.session import make_engine


async def main():
    engine = make_engine(get_settings())
    try:
        async with engine.connect() as connection:
            documents = await connection.scalar(text("SELECT COUNT(*) FROM documents"))
            chunks = await connection.scalar(text("SELECT COUNT(*) FROM chunks"))

            print("Documents:", documents)
            print("Chunks:", chunks)
    finally:
        await engine.dispose()


asyncio.run(main())
