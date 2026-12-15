"""
Tests for src/utils/response.py's OkList() -- specifically that it never
drops the `data` key, unlike oguild.response.Ok() for falsy values.
See tyb-platform/AUDIT.md B1.
"""
import json

import pytest

from src.utils.response import OkList

pytestmark = pytest.mark.asyncio


async def test_ok_list_includes_data_key_when_empty():
    response = OkList([])
    body = json.loads(response.body)
    assert "data" in body
    assert body["data"] == []
    assert body["status_code"] == 200


async def test_ok_list_includes_data_key_when_populated():
    response = OkList([{"id": "1"}, {"id": "2"}])
    body = json.loads(response.body)
    assert body["data"] == [{"id": "1"}, {"id": "2"}]


async def test_ok_list_defaults_message_from_status_code():
    response = OkList([], status_code=201)
    body = json.loads(response.body)
    assert body["message"] == "Created"
    assert body["status_code"] == 201


async def test_ok_list_accepts_explicit_message():
    response = OkList([], message="Nothing found")
    body = json.loads(response.body)
    assert body["message"] == "Nothing found"


async def test_ok_list_passes_through_extra_fields():
    response = OkList([], meta={"total": 0})
    body = json.loads(response.body)
    assert body["meta"] == {"total": 0}


async def test_ok_list_treats_none_as_empty_list():
    response = OkList(None)
    body = json.loads(response.body)
    assert body["data"] == []
