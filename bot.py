from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import asyncio
import httpx
from pathlib import Path
from python_v2ray.downloader import BinaryDownloader
from python_v2ray.tester import ConnectionTester
from python_v2ray.config_parser import parse_uri

app = FastAPI()

# Разрешаем запросы с любых доменов (чтобы Mini App мог достучаться)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SOURCES = [
    "https://raw.githubusercontent.com/miladtahanian/V2RayCFGDumper/refs/heads/main/sub.txt",
    "https://raw.githubusercontent.com/ByeWhiteLists/ByeWhiteLists2/refs/heads/main/ByeWhiteLists2.txt",
]

@app.get("/api/servers")
async def get_servers():
    async with httpx.AsyncClient() as client:
        tasks = [client.get(url, timeout=20) for url in SOURCES]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    uris = []
    for resp in responses:
        if isinstance(resp, Exception) or resp.status_code != 200:
            continue
        text = resp.text
        # Обработка Base64 подписок
        import base64
        try:
            decoded = base64.b64decode(text).decode("utf-8", errors="ignore")
            if "://" in decoded: text = decoded
        except: pass
        
        uris.extend([line.strip() for line in text.splitlines()
                     if line.strip().startswith(("vless://", "vmess://", "trojan://"))])

    # Берем первые 50 для теста, чтобы не ждать вечность
    uris = list(dict.fromkeys(uris))[:50]

    project_root = Path("./v2ray_data")
    project_root.mkdir(exist_ok=True)
    
    try:
        downloader = BinaryDownloader(project_root)
        downloader.ensure_all()
    except Exception as e:
        return {"error": f"Ошибка ядра: {e}"}

    parsed = [p for p in (parse_uri(u) for u in uris) if p]
    if not parsed: return {"error": "Конфиги не распознаны"}

    tester = ConnectionTester(
        vendor_path=str(project_root / "vendor"),
        core_engine_path=str(project_root / "core_engine"),
    )
    
    # Тестируем пинг
    results = tester.test_uris(parsed)
    
    servers = []
    for r in results:
        if r.get("status") == "success" and r.get("ping_ms", -1) > 0:
            servers.append({
                "tag": r.get("tag", "unknown"),
                "ping": r["ping_ms"],
                "uri": r.get("uri", "")
            })

    # Сортируем по пингу (от меньшего к большему)
    servers.sort(key=lambda x: x["ping"])
    
    return {"servers": servers[:15]} # Отдаем топ-15

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)