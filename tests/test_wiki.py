from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.dao.sequence import SequenceDAO
from app.exception.wiki import DontSearchException
from run import app


@pytest.mark.parametrize(
    ('sequence', 'status'),
    [
        (None, DontSearchException.status_code),
        (SimpleNamespace(id=12, number=0, name='Видящий', path_id=3, path=SimpleNamespace(name='Шут')), 200),
    ],
)
def test_sequence_by_path(sequence, status):
    with patch.object(SequenceDAO, 'query_by_path_id', new_callable=AsyncMock, return_value=sequence) as query:
        response = TestClient(app).get('/wiki/path/seq', params={'path_id': 3, 'seq_number': 0})

    query.assert_awaited_once_with(3, 0)
    assert response.status_code == status
    if sequence is None:
        assert response.json()['status_code'] == DontSearchException.status_code
    else:
        assert response.json() == {
            'seq_id': 12, 'number': 0, 'name': 'Видящий', 'path_id': 3, 'path_name': 'Шут',
        }
