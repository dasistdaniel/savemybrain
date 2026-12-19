import os

import uvicorn

from .app import create_app
from .config import Settings

if __name__ == "__main__":
    uvicorn.run(
        create_app(Settings.from_env()),
        host=os.environ.get("SMB_HOST", "0.0.0.0"),
        port=int(os.environ.get("SMB_PORT", "8000")),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
