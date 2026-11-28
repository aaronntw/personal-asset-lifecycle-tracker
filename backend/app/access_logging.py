"""Keep successful container health probes out of the API access log."""
import logging


class HealthCheckFilter(logging.Filter):
    def filter(self, record):
        args = record.args
        # Uvicorn's access record: client, method, path, HTTP version, status.
        if isinstance(args, tuple) and len(args) == 5:
            _, method, path, _, status = args
            if method in ('GET', 'HEAD') and isinstance(path, str):
                if path.split('?', 1)[0] == '/api/health' and isinstance(status, int):
                    return not 200 <= status < 300
        return True


def configure_access_logs():
    logger = logging.getLogger('uvicorn.access')
    if not any(isinstance(item, HealthCheckFilter) for item in logger.filters):
        logger.addFilter(HealthCheckFilter())
