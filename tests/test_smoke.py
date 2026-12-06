"""Smoke tests for package structure."""

import unittest


class SmokeTest(unittest.TestCase):
    """Verify core package modules are importable."""

    def test_package_imports(self) -> None:
        import src
        import src.db
        import src.engine
        import src.server

        self.assertIsNotNone(src)
        self.assertIsNotNone(src.db)
        self.assertIsNotNone(src.engine)
        self.assertIsNotNone(src.server)
