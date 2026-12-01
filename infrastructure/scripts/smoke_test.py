import sys
from urllib.request import urlopen


def check(name: str, url: str) -> bool:
    try:
        with urlopen(url, timeout=3) as response:
            print(f"{name}: HTTP {response.status}")
            return response.status == 200
    except Exception as exc:
        print(f"{name}: FAILED ({type(exc).__name__})")
        return False


success = all(
    [
        check("web", "http://127.0.0.1:5173/"),
        check("api-health", "http://127.0.0.1:8002/health"),
        check("api-ready", "http://127.0.0.1:8002/ready"),
        check("api-v1-health", "http://127.0.0.1:8002/api/v1/health"),
        check("api-dependencies", "http://127.0.0.1:8002/api/v1/health/dependencies"),
        check("api-docs", "http://127.0.0.1:8002/docs"),
        check("mcp-health", "http://127.0.0.1:8001/health"),
    ]
)
sys.exit(0 if success else 1)
