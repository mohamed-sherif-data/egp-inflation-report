import modal

app = modal.App("egp-inflation-report")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("fastapi")
    .add_local_file("index.html", "/root/index.html")
)


@app.function(image=image, min_containers=0)
@modal.asgi_app()
def report():
    from fastapi import FastAPI
    from fastapi.responses import FileResponse, HTMLResponse

    web = FastAPI(title="EGP Inflation Report")

    @web.get("/", response_class=HTMLResponse)
    def index():
        return FileResponse("/root/index.html", media_type="text/html; charset=utf-8")

    @web.get("/health")
    def health():
        return {"ok": True}

    return web
