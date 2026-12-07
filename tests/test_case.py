from datetime import date
from hashlib import sha256

import pytest

from footnote.case import fetch, load_case
from footnote.models import FootnoteError

BODY = b"%PDF-1.7 pretend"


def write(tmp_path, extra="", digest=None):
    digest = digest or sha256(BODY).hexdigest()
    path = tmp_path / "case.toml"
    path.write_text(f'''title = "T"
[[filing]]
company = "A Ltd"
file = "filings/a.pdf"
url = "https://example.test/a.pdf"
sha256 = "{digest}"
published = 2023-05-29
{extra}''')
    return path


def test_entry_is_read(tmp_path):
    entry = load_case(write(tmp_path)).entries[0]
    assert (entry.company, entry.published, entry.basis) == (
        "A Ltd", date(2023, 5, 29), "consolidated")
    assert entry.path == tmp_path / "filings/a.pdf"


def test_override_needs_a_reason(tmp_path):
    extra = '[[filing.override]]\nfield = "revenue"\npage = 5\nlabel = "Sales"\n'
    with pytest.raises(FootnoteError, match="reason"):
        load_case(write(tmp_path, extra))


def test_override_cannot_type_in_a_number(tmp_path):
    extra = ('[[filing.override]]\nfield = "revenue"\npage = 5\nlabel = "Sales"\n'
             'reason = "x"\nvalue = 10\n')
    with pytest.raises(FootnoteError, match="value"):
        load_case(write(tmp_path, extra))


def test_file_outside_the_case_folder_is_refused(tmp_path):
    path = write(tmp_path)
    path.write_text(path.read_text().replace("filings/a.pdf", "../../a.pdf", 1))
    with pytest.raises(FootnoteError, match="outside"):
        load_case(path)


def test_fetch_saves_a_file_whose_hash_matches(tmp_path):
    entry = load_case(write(tmp_path)).entries[0]
    fetch(entry, download=lambda url: BODY)
    assert entry.path.read_bytes() == BODY


def test_fetch_refuses_a_changed_document(tmp_path):
    entry = load_case(write(tmp_path, digest="0" * 64)).entries[0]
    with pytest.raises(FootnoteError, match="hash"):
        fetch(entry, download=lambda url: BODY)
    assert not entry.path.exists()


def test_fetch_refuses_plain_http(tmp_path):
    path = write(tmp_path)
    path.write_text(path.read_text().replace("https://", "http://"))
    with pytest.raises(FootnoteError, match="https"):
        fetch(load_case(path).entries[0], download=lambda url: BODY)
