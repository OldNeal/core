from collections import defaultdict

from app.exception import exceptions, get_exception_codes
from app.exception.beyonder import HaveActivityPointsError
from app.exception.item import ItemDontFindException
from app.exception.newspaper import AlreadyReaderError, ReaderError


def test_custom_error_codes_are_unique():
    by_code = defaultdict(list)
    for error in exceptions:
        if 419 <= error.status_code <= 499 and error.status_code not in {422, 429}:
            by_code[error.status_code].append(error.__name__)
    assert {code: names for code, names in by_code.items() if len(names) > 1} == {}


def test_exception_responses_are_selected_before_grouping():
    beyonder = get_exception_codes(types=['beyonder'])
    item = get_exception_codes(types=['item'])
    newspaper = get_exception_codes(types=['newspaper'])
    assert beyonder[HaveActivityPointsError.status_code]['description'] == HaveActivityPointsError.default_message
    assert item[ItemDontFindException.status_code]['description'] == ItemDontFindException.default_message
    assert newspaper[ReaderError.status_code]['description'] == ReaderError.default_message
    assert newspaper[AlreadyReaderError.status_code]['description'] == AlreadyReaderError.default_message
    assert 'Нет доступа' in newspaper[403]['description']
