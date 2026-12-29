"""The front page's English strings: a valid table, and one entry per marked element.

The table is JSON inside a Python string inside a <script>; an escaped quote
that Python swallows breaks the whole page silently, so this checks it.
"""

from __future__ import annotations

import json
import re
import unittest

from tvtolk.web.player import page_sources


class PageI18nTests(unittest.TestCase):
    def setUp(self):
        self.page = page_sources()
        match = re.search(r"const EN = (\{.*?\n\});", self.page, re.S)
        self.assertIsNotNone(match, "no EN table in the page")
        self.en = json.loads(match.group(1))

    def test_every_marked_element_has_an_english_text(self):
        keys = set(re.findall(r'data-i18n="([^"]+)"', self.page))
        self.assertTrue(keys)
        self.assertEqual(keys - set(self.en), set())

    def test_no_unused_entries(self):
        keys = set(re.findall(r'data-i18n="([^"]+)"', self.page))
        self.assertEqual(set(self.en) - keys, set())

    def test_english_keeps_the_markup_it_replaces(self):
        # A replaced paragraph that held a <code id=...> must keep it, or the
        # script that fills it in finds nothing.
        self.assertTrue(any('id="httpseen"' in v for v in self.en.values()))
