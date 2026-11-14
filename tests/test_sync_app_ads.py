from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError
from scripts.sync_app_ads import merge, parse, sync

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = (ROOT / 'tests/fixtures/public.txt').read_text()
WORKING = (ROOT / 'tests/fixtures/working.txt').read_text()
PERSONAL = (ROOT / 'app-ads.personal.txt').read_text()


class SyncTests(unittest.TestCase):
    def test_working_records_and_identity(self):
        result = merge(PUBLIC, PERSONAL, WORKING)
        self.assertEqual(set(parse(result)), set(parse(WORKING)))
        self.assertIn('cas.ai, 922e6092, DIRECT', result)
        self.assertEqual(merge(PUBLIC, PERSONAL, result), result)

    def test_new_public_record(self):
        source = PUBLIC + '\nexample.com, new, DIRECT\n'
        result = merge(source, PERSONAL, WORKING)
        self.assertIn('example.com, new, DIRECT', result)
        self.assertTrue(set(parse(WORKING)) <= set(parse(result)))

    def test_duplicates(self):
        result = merge(PUBLIC + PUBLIC, PERSONAL, WORKING)
        lines = [s for s in result.splitlines() if s and not s.startswith('#')]
        self.assertEqual(len(lines), len(set(lines)))

    def test_directives(self):
        result = merge('OWNERDOMAIN=other.com\na.com, 1, DIRECT', 'OWNERDOMAIN=mine.com\nINVENTORYPARTNERDOMAIN=partner.com', 'a.com, 1, DIRECT')
        self.assertNotIn('OWNERDOMAIN=other.com', result)
        self.assertIn('INVENTORYPARTNERDOMAIN=partner.com', result)

    def test_failures_leave_bytes_unchanged(self):
        cases = [URLError('offline'), HTTPError('url', 500, 'error', {}, None), '', '<html>Error</html>', 'example.com, partial, DIRECT', PUBLIC[:-50]]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            personal = Path(directory) / 'personal.txt'
            personal.write_text(PERSONAL)
            output.write_text(WORKING)
            for case in cases:
                with self.subTest(case=str(case)[:40]):
                    def fetch():
                        if isinstance(case, Exception):
                            raise case
                        return case
                    with self.assertRaises((ValueError, URLError)):
                        sync(output, personal, fetch)
                    self.assertEqual(output.read_text(), WORKING)

    def test_second_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            personal = Path(directory) / 'personal.txt'
            output.write_text(WORKING)
            personal.write_text(PERSONAL)
            sync(output, personal, lambda: PUBLIC)
            before = output.stat().st_mtime_ns
            self.assertFalse(sync(output, personal, lambda: PUBLIC))
            self.assertEqual(before, output.stat().st_mtime_ns)
