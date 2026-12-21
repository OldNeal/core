import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from run import app


class HealthTests(unittest.TestCase):
    def test_ping_endpoints(self):
        with TestClient(app) as client:
            for path, function in (('postgres', 'ping_db'), ('redis', 'redis_ping')):
                with self.subTest(path=path), patch(
                    f'app.api.endpoints.health.{function}', new_callable=AsyncMock, return_value='12'
                ) as ping:
                    response = client.get(f'/health/{path}')
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), {'ping_ms': 12})
                    ping.assert_awaited_once()

    def test_unavailable_stores_return_503(self):
        with TestClient(app) as client:
            for path, function, result in (
                ('postgres', 'ping_db', RuntimeError('private connection details')),
                ('redis', 'redis_ping', None),
            ):
                with self.subTest(path=path), patch(
                    f'app.api.endpoints.health.{function}', new_callable=AsyncMock
                ) as ping:
                    if isinstance(result, Exception):
                        ping.side_effect = result
                    else:
                        ping.return_value = result
                    response = client.get(f'/health/{path}')
                    self.assertEqual(response.status_code, 503)
                    self.assertNotIn('private connection details', response.text)
