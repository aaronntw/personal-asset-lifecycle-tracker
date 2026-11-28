import logging
import pytest
from backend.app.access_logging import HealthCheckFilter, configure_access_logs


@pytest.mark.parametrize('method,path,status,expected', [
    ('GET', '/api/health', 200, False),
    ('GET', '/api/health?probe=container', 200, False),
    ('GET', '/api/health', 500, True),
    ('GET', '/api/health', 503, True),
    ('GET', '/api/health', 401, True),
    ('GET', '/api/state', 200, True),
    ('POST', '/api/health', 200, True),
    ('GET', '/api/health-other', 200, True),
])
def test_probe_filter_preserves_failures_and_other_requests(method, path, status, expected):
    record = logging.LogRecord('uvicorn.access', logging.INFO, '', 0,
                               '%s - "%s %s HTTP/%s" %d',
                               ('127.0.0.1:1234', method, path, '1.1', status), None)
    assert HealthCheckFilter().filter(record) is expected


def test_unstructured_logs_and_repeated_startup():
    assert HealthCheckFilter().filter(logging.makeLogRecord({'msg':'Other log message'}))
    configure_access_logs()
    configure_access_logs()
    assert sum(isinstance(f, HealthCheckFilter) for f in logging.getLogger('uvicorn.access').filters) == 1
