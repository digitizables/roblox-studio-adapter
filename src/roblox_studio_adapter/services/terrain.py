"""Long Studio calls for terrain writes.

The adapter does not generate terrain and does not import the terrain plugin.
This service only runs a Luau program with a timeout that fits a channel write,
and it reads the region back when that call times out.
"""

from __future__ import annotations

from typing import Any, Callable

from roblox_studio_adapter.errors import TerrainWriteUnconfirmed, TimeoutError
from roblox_studio_adapter.services.luau import LuauService
from roblox_studio_adapter.session import Session

Call = Callable[[str, float], Any]


def run_terrain_write(
    call: Call,
    code: str,
    *,
    timeout: float,
    readback: str | None = None,
    read_timeout: float = 120.0,
) -> Any:
    """Run ``code``. On a timeout, run ``readback`` once and raise with its result."""
    try:
        return call(code, timeout)
    except TimeoutError as exc:
        if not readback:
            raise
        try:
            observed = call(readback, read_timeout)
        except Exception as read_exc:
            raise TimeoutError(f"{exc} A follow-up read also failed: {read_exc}") from exc
        raise TerrainWriteUnconfirmed(
            f"{exc} The write may have landed. Read the region before trying again. Readback: {observed}",
            observed,
        ) from exc


class TerrainService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def execute(
        self,
        code: str,
        *,
        timeout: float = 300.0,
        readback: str | None = None,
    ) -> Any:
        """Run one Edit Luau program. Pass ``readback`` for a write that can outlive the timeout."""
        luau = LuauService(self.session)

        def call(body: str, limit: float) -> Any:
            return luau.run_json(body, datamodel="Edit", allow_unyielding=True, timeout=limit)

        return run_terrain_write(call, code, timeout=timeout, readback=readback)
