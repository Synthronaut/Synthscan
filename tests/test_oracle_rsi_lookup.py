import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from oracle.rsi_lookup import LookupCache, parse_profile_html


class OracleRsiLookupTests(unittest.TestCase):
    def test_public_main_org_is_parsed(self):
        page = '''<div class="main-org right-col visibility-V"><div class="thumb"><a href="/orgs/TESTORG"><img src="/logo.png" /></a></div><div class="info"><p><a href="/orgs/TESTORG" class="value data10">The Test Org</a></p></div></div>'''
        self.assertEqual(parse_profile_html(page), {"status": "found", "name": "The Test Org", "sid": "TESTORG"})

    def test_redacted_hidden_and_missing_org_are_distinct(self):
        self.assertEqual(parse_profile_html('<div class="main-org right-col visibility-R">Redacted</div>'), {"status": "redacted"})
        self.assertEqual(parse_profile_html('<div class="main-org right-col visibility-H">Hidden</div>'), {"status": "hidden"})
        self.assertEqual(parse_profile_html('<main>no organization</main>'), {"status": "hidden"})
        self.assertEqual(parse_profile_html('<div class="main-org right-col visibility-V">No org</div>'), {"status": "none"})

    def test_cache_avoids_repeated_upstream_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = LookupCache(Path(directory) / "citizens.sqlite3")
            result = {"status": "found", "name": "The Test Org", "sid": "TESTORG"}
            with patch("oracle.rsi_lookup.fetch_profile", return_value=result) as fetch:
                self.assertEqual(cache.lookup("Pilot-One", now=1000), result)
                self.assertEqual(cache.lookup("pilot-one", now=1100), result)
                fetch.assert_called_once_with("Pilot-One")


if __name__ == "__main__":
    unittest.main()
