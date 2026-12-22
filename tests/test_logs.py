import logging

from app import logs


def _record(path):
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                             ("10.0.0.1:5000", "GET", path, "1.1", 200), None)


def test_query_string_is_dropped():
    r = _record("/api/autocomplete?q=12%20kauri%20st%20te%20aro&country=NZ")
    assert logs.DropQueryStrings().filter(r)
    assert r.getMessage() == '10.0.0.1:5000 - "GET /api/autocomplete HTTP/1.1" 200'
    assert "kauri" not in r.getMessage()


def test_path_without_query_is_unchanged():
    r = _record("/api/status")
    logs.DropQueryStrings().filter(r)
    assert r.getMessage() == '10.0.0.1:5000 - "GET /api/status HTTP/1.1" 200'


def test_install_is_idempotent():
    logs.install(); logs.install()
    assert sum(isinstance(f, logs.DropQueryStrings) for f in logging.getLogger("uvicorn.access").filters) == 1
