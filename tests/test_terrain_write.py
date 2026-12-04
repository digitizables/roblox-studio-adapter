"""Terrain write timeout and the stderr tail used when a call expires."""

from __future__ import annotations

import unittest

from roblox_studio_adapter.errors import TerrainWriteUnconfirmed, TimeoutError
from roblox_studio_adapter.services.terrain import run_terrain_write
from roblox_studio_adapter.transport import StdioTransport


class StderrTailTests(unittest.TestCase):
    def test_short_stderr_does_not_raise(self) -> None:
        transport = StdioTransport.__new__(StdioTransport)
        transport._stderr = ["mcp started"]
        self.assertEqual(transport.stderr_tail(), "stderr: mcp started")
        transport._stderr = ["one", "two", "three", "four", "five"]
        self.assertEqual(transport.stderr_tail(), "stderr: two | three | four | five")


class TerrainWriteTests(unittest.TestCase):
    def test_timeout_returns_the_readback_and_does_not_retry_the_write(self) -> None:
        calls: list[str] = []

        def call(code: str, timeout: float) -> dict:
            del timeout
            calls.append(code)
            if code == "write":
                raise TimeoutError("execute_luau exceeded 300s")
            return {"ok": True, "water": 12}

        with self.assertRaises(TerrainWriteUnconfirmed) as caught:
            run_terrain_write(call, "write", timeout=300, readback="read")
        self.assertEqual(calls, ["write", "read"])
        self.assertEqual(caught.exception.readback, {"ok": True, "water": 12})

    def test_timeout_without_a_readback_is_the_original_error(self) -> None:
        def call(code: str, timeout: float) -> dict:
            del code, timeout
            raise TimeoutError("execute_luau exceeded 300s")

        with self.assertRaises(TimeoutError) as caught:
            run_terrain_write(call, "write", timeout=300)
        self.assertNotIsInstance(caught.exception, TerrainWriteUnconfirmed)


if __name__ == "__main__":
    unittest.main()
