"""Real-time 3D backdrops for the low-poly profile using three.js in headless Chromium.

Free and GPU-less: Chromium renders WebGL in software (SwiftShader). The bundled scene page and a
vendored copy of three.js (MIT) are served from a local loopback server. This module is optional:
if Playwright or Chromium is missing, callers fall back to the Pillow renderer.
"""
from __future__ import annotations

import functools
import http.server
import io
import threading
from pathlib import Path
from typing import Any

WEB_DIR = Path(__file__).parent / "web"
CHROMIUM_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]


class WebGLUnavailable(RuntimeError):
    """Raised when the 3D backend cannot start; the caller should fall back."""


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:  # keep render logs clean
        pass


class WebGLBackdrop:
    """Context manager that returns a PIL image of the 3D scene for a given moment."""

    def __init__(self, width: int = 720, height: int = 1280, page: str = "lowpoly_scene.html") -> None:
        self.width, self.height, self.page_name = width, height, page
        self._scene = None

    def __enter__(self) -> "WebGLBackdrop":
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise WebGLUnavailable("Playwright is not installed (pip install playwright).") from exc
        handler = functools.partial(_Quiet, directory=str(WEB_DIR))
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        try:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(args=CHROMIUM_ARGS)
            self._page = self._browser.new_page(viewport={"width": self.width, "height": self.height})
            self._log: list[str] = []
            self._page.on("console", lambda m: self._log.append(f"console.{m.type}: {m.text}"))
            self._page.on("pageerror", lambda e: self._log.append(f"pageerror: {e}"))
            self._page.goto(f"http://127.0.0.1:{self._server.server_port}/{self.page_name}?w={self.width}&h={self.height}")
            self._page.wait_for_function("window.ready === true", timeout=45000)
        except Exception as exc:  # browser missing, launch or load failure
            self.__exit__(None, None, None)
            detail = " | ".join(getattr(self, "_log", [])[-6:])
            raise WebGLUnavailable(f"Chromium WebGL backend failed to start: {str(exc)[:200]} Browser log: {detail}") from exc
        return self

    def __exit__(self, *exc: Any) -> None:
        for name, closer in (("_browser", "close"), ("_pw", "stop"), ("_server", "shutdown")):
            target = getattr(self, name, None)
            if target is not None:
                try:
                    getattr(target, closer)()
                except Exception:
                    pass

    def frame(self, motif: str, seconds: float, progress: float, shot: int = 0, cue: str | None = None, cue_progress: float = 0.0) -> Any:
        from PIL import Image
        if motif != self._scene:
            self._page.evaluate("name => window.setScene(name)", motif)
            self._scene = motif
        self._page.evaluate("([t, p, s, c, cp]) => window.renderAt(t, p, s, c, cp)",
                            [seconds, max(0.0, min(1.0, progress)), int(shot), cue, max(0.0, min(1.0, cue_progress))])
        return Image.open(io.BytesIO(self._page.screenshot(type="png"))).convert("RGB")

    def state_frame(self, state: dict[str, Any]) -> Any:
        """Draw a scene state (see factflow.workshop.scene_state); only for pages that define renderState."""
        from PIL import Image
        self._page.evaluate("s => window.renderState(s)", state)
        return Image.open(io.BytesIO(self._page.screenshot(type="png"))).convert("RGB")
