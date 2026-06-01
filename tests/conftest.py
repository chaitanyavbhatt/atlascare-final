"""Shared test fixtures."""

import pytest
from atlascare import data_store

@pytest.fixture(autouse=True)
def reset_store():
    """Reset the datastore before and after each test"""
    data_store.get_store.cache_clear()
    yield
    data_store.get_store.cache_clear()
