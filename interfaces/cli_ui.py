import asyncio

from core.models import IncomingEvent
from core.orchestrator import handle


async def main():
    import getpass

    from vision_ar import face_lock

    if face_lock.file.exists() and not face_lock.verify(getpass.getpass("PIN: ")):
        return
    mode = "fast"
    while True:
        text = input(mode + "> ").strip()
        if text == "/exit":
            break
        if text in ("fast", "private", "smart", "deep"):
            mode = text
            continue
        if not text:
            continue
        result = await handle(IncomingEvent(text=text, source="cli", mode=mode))
        print(result.text)
        if result.confirmation:
            cmd = "/yes " if input("Подтвердить (да)? ") == "да" else "/no "
            print(
                (
                    await handle(
                        IncomingEvent(
                            text=cmd + result.confirmation, source="cli", mode=mode
                        )
                    )
                ).text
            )


if __name__ == "__main__":
    asyncio.run(main())
