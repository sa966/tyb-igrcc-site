"""Paginated list endpoints must always include `data` (an empty list when
nothing matches). oguild's Ok() drops falsy `data`, so these routes use OkList.
"""
import json
from unittest.mock import AsyncMock, Mock, patch

import pytest


def _request(user=None):
    req = Mock()
    req.query_params = {}
    req.state = Mock()
    req.state.current_user = user or {"sub": "u1", "account_type": "admin"}
    return req


EMPTY = {"data": [], "meta": {"page": 1, "page_size": 50, "total": 0, "total_pages": 0}}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "module, func, manager_cls, manager_method",
    [
        ("src.modules.tee_box.router", "get_tee_boxes", "TeeBoxManager", "get_tee_boxes"),
        ("src.modules.scorecard.router", "get_scorecards", "ScorecardManager", "get_scorecards"),
        ("src.modules.tournament.router", "get_tournaments", "TournamentManager", "get_tournaments"),
        ("src.modules.collection.router", "get_all_collection", "CollectionManager", "get_data"),
    ],
)
async def test_empty_list_endpoints_keep_data_key(module, func, manager_cls, manager_method):
    import importlib
    import inspect

    mod = importlib.import_module(module)
    with patch.object(mod, manager_cls) as Mgr:
        setattr(Mgr.return_value, manager_method, AsyncMock(return_value=EMPTY))
        fn = getattr(mod, func)
        kwargs = {}
        for name in inspect.signature(fn).parameters:
            if name == "request":
                kwargs[name] = _request()
            elif name == "db":
                kwargs[name] = Mock()
            elif name == "collection":
                kwargs[name] = "clubs"
        response = await fn(**kwargs)
    body = json.loads(response.body)
    assert body["data"] == []
    assert body["meta"]["total"] == 0
