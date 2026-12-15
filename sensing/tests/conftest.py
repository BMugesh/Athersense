"""Pytest configuration for Phase 8.1 sensing tests."""

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "gpu: marks tests requiring Sionna RT GPU ray-tracing execution")
