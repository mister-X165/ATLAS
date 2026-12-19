if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(
        "interfaces.web_api:app",
        host="127.0.0.1",
        port=int(os.getenv("ATLAS_PORT", "8765")),
    )
