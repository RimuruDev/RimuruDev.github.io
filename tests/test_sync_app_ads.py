from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError
from scripts.sync_app_ads import MIN_LINES, parse, sync, validate

ROOT = Path(__file__).resolve().parents[1]
FULL = (ROOT / 'tests/fixtures/working.txt').read_text()
PUBLIC = (ROOT / 'tests/fixtures/public.txt').read_text()


class SyncTests(unittest.TestCase):
    def test_full_file_replaces_previous_and_allows_official_removals(self):
        previous = FULL + 'example.com, obsolete, DIRECT\n'
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            output.write_text(previous)
            self.assertTrue(sync(output, lambda: FULL))
            self.assertEqual(output.read_text(), FULL)
            self.assertNotIn('example.com, obsolete, DIRECT', output.read_text())

    def test_new_account_record(self):
        source = FULL + 'example.com, new-account-record, DIRECT\n'
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            output.write_text(FULL)
            sync(output, lambda: source)
            self.assertIn('example.com, new-account-record, DIRECT', output.read_text())

    def test_official_formatting_and_duplicates_are_preserved(self):
        source = FULL + '\n# Duplicate supplied by CAS\ncas.ai, 922e6092, DIRECT\n'
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            output.write_text(FULL)
            sync(output, lambda: source)
            self.assertEqual(output.read_text(), source)

    def test_directives(self):
        records = parse('OWNERDOMAIN=mine.com\nINVENTORYPARTNERDOMAIN=partner.com\na.com, 1, DIRECT')
        self.assertEqual(records, ['OWNERDOMAIN=mine.com', 'INVENTORYPARTNERDOMAIN=partner.com', 'a.com, 1, DIRECT'])

    def test_failures_leave_bytes_unchanged(self):
        cases = [URLError('offline'), HTTPError('url', 500, 'error', {}, None), '', '<html>Error</html>', 'example.com, partial, DIRECT', 'cas.ai, id, DIRECT']
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            original = output.write_text(FULL)
            for case in cases:
                with self.subTest(case=str(case)[:40]):
                    def fetch():
                        if isinstance(case, Exception):
                            raise case
                        return case
                    with self.assertRaises((ValueError, URLError)):
                        sync(output, fetch)
                    self.assertEqual(output.read_text(), FULL)

    def test_suspiciously_truncated_response_is_rejected(self):
        lines = ['OwnerDomain=cas.ai', 'cas.ai, id, DIRECT']
        lines.extend(f'example-{index}.com, id, DIRECT' for index in range(MIN_LINES - len(lines)))
        source = '\n'.join(lines) + '\n'
        self.assertEqual(len(parse(source)), MIN_LINES)
        with self.assertRaisesRegex(ValueError, 'сокращение'):
            validate(source, FULL)

    def test_second_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'app-ads.txt'
            output.write_text(FULL)
            before = output.stat().st_mtime_ns
            self.assertFalse(sync(output, lambda: FULL))
            self.assertEqual(before, output.stat().st_mtime_ns)

    def test_real_public_source_remains_valid(self):
        self.assertGreaterEqual(len(validate(PUBLIC)), MIN_LINES)
