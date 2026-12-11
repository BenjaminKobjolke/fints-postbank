import pytest
from fints.client import DATA_BLOB_MAGIC
from fints.utils import compress_datablob

from fintts_postbank.show_session import decode_session


def test_decode_session_returns_data():
    blob = compress_datablob(DATA_BLOB_MAGIC, 1, {"system_id": "abc", "bpd_version": 7})
    version, data = decode_session(blob)
    assert version == 1
    assert data["system_id"] == "abc"


def test_decode_session_rejects_junk():
    with pytest.raises(ValueError):
        decode_session(b"not a session")
    with pytest.raises(ValueError):
        decode_session(DATA_BLOB_MAGIC + b";1;1;garbage")
