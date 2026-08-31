"""pytest ortam ayarları — testlerde scheduler/production yan etkileri devre dışı kalsın."""

from __future__ import annotations

import os

os.environ["APP_ENV"] = "test"
