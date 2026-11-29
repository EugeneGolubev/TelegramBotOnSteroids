from unittest.mock import MagicMock

import bot.indexers as indexers


def test_select_indexer_provider_prefers_prowlarr(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "prowlarr-key")
    monkeypatch.setenv("JACKETT_API_KEY", "jackett-key")

    assert indexers.select_indexer_provider() == "prowlarr"


def test_select_indexer_provider_falls_back_to_jackett(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "")
    monkeypatch.setenv("JACKETT_API_KEY", "jackett-key")

    assert indexers.select_indexer_provider() == "jackett"


def test_select_indexer_provider_falls_back_to_legacy_jackett_json(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "")
    monkeypatch.setenv("JACKETT_API_KEY", "")
    monkeypatch.setattr(indexers.jackett, "load_config", lambda: {"jackett_api_key": "legacy-key"})

    assert indexers.select_indexer_provider() == "jackett"


def test_search_prowlarr_uses_api_search_and_normalizes_results(monkeypatch):
    monkeypatch.setenv("PROWLARR_URL", "http://prowlarr:9696")
    monkeypatch.setenv("PROWLARR_API_KEY", "secret-key")
    monkeypatch.setenv("PROWLARR_DEFAULT_INDEXER", "all")

    payload = [
        {
            "title": "Test Torrent",
            "downloadUrl": "http://prowlarr:9696/1/download?apikey=redacted",
            "size": 104857600,
            "seeders": 42,
            "indexer": "Indexer One",
        }
    ]
    response = MagicMock(ok=True)
    response.json.return_value = payload
    calls = []

    def fake_get(url, headers, params, timeout):
        calls.append((url, params, timeout))
        return response

    monkeypatch.setattr(indexers.requests, "get", fake_get)

    results = indexers.search_prowlarr("Ubuntu 24.04", max_results=5)

    assert calls == [
        (
            "http://prowlarr:9696/api/v1/search",
            {"query": "ubuntu 24.04", "type": "search"},
            indexers.PROWLARR_SEARCH_TIMEOUT_SECONDS,
        )
    ]
    assert results == [
        {
            "title": "Test Torrent",
            "size": 100,
            "seeders": 42,
            "tracker": "Indexer One",
            "magnet": "http://prowlarr:9696/1/download?apikey=redacted",
        }
    ]


def test_normalize_prowlarr_results_defaults_to_thirty_items():
    items = [
        {
            "title": f"Torrent {number}",
            "magnetUrl": f"magnet:?xt=urn:btih:{number}",
        }
        for number in range(31)
    ]

    results = indexers.normalize_prowlarr_results(items)

    assert len(results) == 30


def test_search_torrents_uses_jackett_fallback(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "")
    monkeypatch.setenv("JACKETT_API_KEY", "jackett-key")
    monkeypatch.setattr(indexers.jackett, "search_torrents", lambda q, max_results=10: [{"title": q}])

    assert indexers.search_torrents("fallback") == [{"title": "fallback"}]


def test_search_torrents_returns_empty_for_failed_prowlarr_response(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "prowlarr-key")
    monkeypatch.setattr(indexers, "PROWLARR_SEARCH_ATTEMPTS", 1)
    response = MagicMock(ok=False, text="")
    monkeypatch.setattr(indexers.requests, "get", lambda *a, **kw: response)

    assert indexers.search_torrents("anything") == []


def test_search_torrents_returns_empty_for_malformed_prowlarr_response(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "prowlarr-key")
    monkeypatch.setattr(indexers, "PROWLARR_SEARCH_ATTEMPTS", 1)
    response = MagicMock(ok=True, text="<not xml")
    monkeypatch.setattr(indexers.requests, "get", lambda *a, **kw: response)

    assert indexers.search_torrents("anything") == []


def test_search_prowlarr_retries_empty_response(monkeypatch):
    monkeypatch.setenv("PROWLARR_API_KEY", "prowlarr-key")
    empty_response = MagicMock(ok=True)
    empty_response.json.return_value = []
    success_response = MagicMock(ok=True)
    success_response.json.return_value = [
        {"title": "Available later", "magnetUrl": "magnet:?xt=urn:btih:abc"}
    ]
    request = MagicMock(side_effect=[empty_response, success_response])
    delay = MagicMock()
    monkeypatch.setattr(indexers.requests, "get", request)
    monkeypatch.setattr(indexers.time, "sleep", delay)

    results = indexers.search_prowlarr("query")

    assert results[0]["title"] == "Available later"
    assert request.call_count == 2
    delay.assert_called_once_with(indexers.PROWLARR_RETRY_DELAY_SECONDS)
