import asyncio

from app.providers.northwind import NorthwindProvider


async def main() -> None:
    provider = NorthwindProvider()
    result = await provider.chat(
        model="northwind-1",
        messages=[{"role": "user", "content": "Hi"}],
    )
    print(f"Reply: {result.reply}")
    print(f"Tokens in: {result.tokens_in}")
    print(f"Tokens out: {result.tokens_out}")


if __name__ == "__main__":
    asyncio.run(main())
