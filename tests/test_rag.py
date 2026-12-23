from concurrent.futures import ThreadPoolExecutor

from rag.chunker import OVERLAP, WINDOW, chunk_file
from rag.indexer import build_index
from rag.retriever import format_chunks, retrieve

SOURCE = '''import os

@cached
def first():
    return "é"


class Box:
    size = 1

    def open(self):
        return 1

    def close(self):
        return 2
'''


def test_python_chunks_follow_functions_and_methods():
    spans = [(c.start, c.end, c.text.strip().splitlines()[0]) for c in chunk_file("a.py", SOURCE)]
    assert spans == [(1, 2, "import os"), (3, 5, "@cached"), (6, 10, "class Box:"), (11, 12, "def open(self):"), (14, 15, "def close(self):")]


def test_other_files_use_overlapping_windows():
    chunks = chunk_file("a.md", "\n".join(f"line {i}" for i in range(1, 101)))
    assert [(c.start, c.end) for c in chunks] == [(1, 40), (31, 70), (61, 100)]
    assert chunks[0].text.splitlines()[-OVERLAP:] == chunks[1].text.splitlines()[:OVERLAP] and len(chunks[1].text.splitlines()) == WINDOW


def test_retrieves_the_right_file(tmp_path):
    (tmp_path / "mail.py").write_text("def send_email(to, subject):\n    return smtp.deliver(to, subject)\n", encoding="utf-8")
    (tmp_path / "tax.py").write_text("def sales_tax(price, rate):\n    return price * rate\n", encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\xff\xfe")
    top = retrieve(build_index(tmp_path), "how is tax calculated on a price?", k=1)
    assert [(c.path, c.start, c.end) for c in top] == [("tax.py", 1, 2)]
    assert format_chunks(top).startswith("--- tax.py:1-2\ndef sales_tax")


def test_empty_repo(tmp_path):
    assert retrieve(build_index(tmp_path), "anything") == []


def test_indexes_build_in_parallel(sample):
    with ThreadPoolExecutor(3) as pool:
        counts = list(pool.map(lambda _: build_index(sample).count(), range(3)))
    assert counts[0] > 0 and len(set(counts)) == 1
