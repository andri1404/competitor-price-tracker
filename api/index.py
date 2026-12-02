"""Entry point serverless Vercel.

Vercel (runtime Python) mencari variabel `app` ASGI di file ini.
Seluruh path diarahkan ke aplikasi FastAPI via vercel.json.
"""

import os
import sys

# Pastikan root proyek ada di sys.path (normally sudah otomatis di builder
# @vercel/python, ini sekadar pengaman).
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from price_tracker.api import app  # noqa: E402,F401
