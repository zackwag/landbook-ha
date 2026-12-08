"""Tests for the Repairs issue raised for products not in PRODUCT_PLATFORMS."""

from __future__ import annotations

import urllib.parse

import pytest

from custom_components.landbook.const import DOMAIN

from .conftest import make_config_entry, make_hass, register_entry


async def _setup(hass, product_key, entry_id="e1"):
    from custom_components.landbook import async_setup, async_setup_entry

    entry = make_config_entry(hass, entry_id=entry_id, uid="u1")
    entry.data["product_key"] = product_key
    entry.data["product_name"] = "ECO-WORTHY PPS2400"
    register_entry(hass, entry)
    await async_setup(hass, {})
    await async_setup_entry(hass, entry)
    return entry


@pytest.mark.asyncio
async def test_unverified_product_raises_prefilled_issue(mock_landbook_api):
    hass = make_hass()
    await _setup(hass, "p11uvc")

    mock_landbook_api.create_issue.assert_called_once()
    args, kwargs = mock_landbook_api.create_issue.call_args
    assert args[1:] == (DOMAIN, "unverified_device_p11uvc")
    assert kwargs["is_fixable"] is False
    assert kwargs["translation_key"] == "unverified_device"
    assert kwargs["translation_placeholders"] == {
        "product_name": "ECO-WORTHY PPS2400",
        "product_key": "p11uvc",
    }
    url = urllib.parse.urlsplit(kwargs["learn_more_url"])
    assert url.path == "/zackwag/landbook-ha/issues/new"
    assert urllib.parse.parse_qs(url.query) == {
        "template": ["new_device.yml"],
        "title": ["Add support for ECO-WORTHY PPS2400"],
        "product": ["ECO-WORTHY PPS2400"],
        "product_key": ["p11uvc"],
    }
    mock_landbook_api.delete_issue.assert_not_called()


@pytest.mark.asyncio
async def test_verified_product_clears_issue(mock_landbook_api):
    """A release that adds the product clears the issue on the next setup."""
    hass = make_hass()
    await _setup(hass, "p11vkW")

    mock_landbook_api.create_issue.assert_not_called()
    mock_landbook_api.delete_issue.assert_called_once_with(hass, DOMAIN, "unverified_device_p11vkW")


@pytest.mark.asyncio
async def test_remove_last_entry_for_product_clears_issue(mock_landbook_api):
    from custom_components.landbook import async_remove_entry

    hass = make_hass()
    entry = await _setup(hass, "p11uvc")

    await async_remove_entry(hass, entry)

    mock_landbook_api.delete_issue.assert_called_once_with(hass, DOMAIN, "unverified_device_p11uvc")


@pytest.mark.asyncio
async def test_remove_keeps_issue_while_another_entry_has_product(mock_landbook_api):
    from custom_components.landbook import async_remove_entry

    hass = make_hass()
    first = await _setup(hass, "p11uvc", entry_id="e1")
    await _setup(hass, "p11uvc", entry_id="e2")

    await async_remove_entry(hass, first)

    mock_landbook_api.delete_issue.assert_not_called()
