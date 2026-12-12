import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import ac_quote_book as aq


def run(path, *argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = aq.main(["--file", path] + list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "book.json")

    def r(self, *argv):
        return run(self.path, *argv)


class Parsing(unittest.TestCase):
    def test_amount(self):
        self.assertEqual(aq.parse_amount("1500"), 150000)
        self.assertEqual(aq.fmt_amount(150000), "Rs 1500.00")

    def test_amount_rejects(self):
        for bad in ("-1", "abc", "1.234", "NaN"):
            with self.assertRaises(aq.BookError):
                aq.parse_amount(bad)

    def test_metres_and_floor(self):
        self.assertEqual(aq.parse_metres("6"), 6)
        for bad in ("-1", "1.5", "abc"):
            with self.assertRaises(aq.BookError):
                aq.parse_metres(bad)
        with self.assertRaises(aq.BookError):
            aq.parse_whole("-2", "floor")

    def test_extra(self):
        self.assertEqual(aq.parse_extra("remote=300"), {"label": "remote", "amount": 30000})
        with self.assertRaises(aq.BookError):
            aq.parse_extra("nolabel")


class Site(Base):
    def test_set_site(self):
        code, out, _ = self.r("site", "--pipe", "6", "--floor", "3")
        self.assertEqual(code, 0)
        self.assertIn("site: copper pipe 6 m, floor 3", out)

    def test_site_partial_update(self):
        self.r("site", "--pipe", "6", "--floor", "3")
        _, out, _ = self.r("site", "--floor", "5")
        self.assertIn("site: copper pipe 6 m, floor 5", out)

    def test_defaults(self):
        self.r("site")
        _, out, _ = self.r("site")
        self.assertIn("copper pipe 0 m, floor 0", out)


class Quotes(Base):
    def setUp(self):
        super().setUp()
        self.r("site", "--pipe", "6", "--floor", "3")

    def test_quote_total(self):
        code, out, _ = self.r("quote", "Cool Air", "--base", "1500", "--on", "2026-12-10",
                              "--pipe-per-m", "500", "--pipe-included", "3",
                              "--floor-per-floor", "300", "--floor-from", "1")
        self.assertEqual(code, 0)
        self.assertIn("quote cool-air: Cool Air on 2026-12-10, total for this flat Rs 3600.00", out)

    def test_incomplete_marked(self):
        _, out, _ = self.r("quote", "QuickFix", "--base", "999", "--on", "2026-12-10")
        self.assertIn("total for this flat Rs 999.00 (incomplete)", out)

    def test_duplicate_quote(self):
        self.r("quote", "Cool Air", "--base", "1500", "--on", "2026-12-10")
        code, _, err = self.r("quote", "cool air", "--base", "1400", "--on", "2026-12-11")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_bad_extra(self):
        code, _, err = self.r("quote", "X", "--base", "100", "--on", "2026-12-10",
                              "--extra", "nolabel")
        self.assertEqual(code, 2)
        self.assertIn("LABEL=AMOUNT", err)

    def test_negative_base_rejected(self):
        code, _, err = self.r("quote", "X", "--base", "-100", "--on", "2026-12-10")
        self.assertEqual(code, 2)
        self.assertIn("zero or more", err)


class Report(Base):
    def setUp(self):
        super().setUp()
        self.r("site", "--pipe", "6", "--floor", "3")
        # complete: 1500 + 3x500 pipe + 2x300 floor = 3600
        self.r("quote", "Cool Air", "--base", "1500", "--on", "2026-12-10",
               "--pipe-per-m", "500", "--pipe-included", "3",
               "--floor-per-floor", "300", "--floor-from", "1")
        # incomplete: no pipe rate, no floor charge
        self.r("quote", "QuickFix", "--base", "999", "--on", "2026-12-10")
        # incomplete: pipe priced, floor not
        self.r("quote", "Metro Cool", "--base", "2000", "--on", "2026-12-10",
               "--pipe-per-m", "450", "--pipe-included", "0")
        # complete: 1800 + 3x600 pipe + 3x200 floor + stand 700 + gas 900 + remote 300 = 6100
        self.r("quote", "Stand Co", "--base", "1800", "--on", "2026-12-11",
               "--pipe-per-m", "600", "--pipe-included", "3",
               "--floor-per-floor", "200", "--floor-from", "0",
               "--stand", "700", "--gas", "900", "--extra", "remote=300")

    def test_complete_section_and_parts(self):
        code, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertEqual(code, 0)
        self.assertIn("complete quotes, cheapest first:", out)
        self.assertIn("  cool-air: Rs 3600.00", out)
        self.assertIn("pipe 3 m x Rs 500.00 = Rs 1500.00", out)
        self.assertIn("floor 2 x Rs 300.00 = Rs 600.00", out)
        self.assertIn("  stand-co: Rs 6100.00", out)
        self.assertIn("stand Rs 700.00", out)
        self.assertIn("gas top-up Rs 900.00", out)
        self.assertIn("remote Rs 300.00", out)

    def test_incomplete_section(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertIn("incomplete, the total will grow:", out)
        self.assertIn("  quickfix: Rs 999.00 logged so far", out)
        self.assertIn("! NO PIPE RATE for the 6 m beyond the 0 m included", out)
        self.assertIn("! NO FLOOR CHARGE for 3 floor(s) above 0", out)
        self.assertIn("  metro-cool: Rs 4700.00 logged so far", out)
        self.assertIn("! NO FLOOR CHARGE for 3 floor(s) above 0", out)

    def test_spread(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertIn("spread among complete quotes: Rs 3600.00 to Rs 6100.00, difference Rs 2500.00", out)
        self.assertIn("over the cheapest: stand-co Rs 2500.00", out)

    def test_as_of_excludes_later_quote(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-10")
        self.assertNotIn("stand-co", out)
        self.assertIn("only one complete quote logged, so there is nothing to compare yet", out)

    def test_no_quotes(self):
        empty = os.path.join(self.dir.name, "empty.json")
        code, out, _ = run(empty, "report", "--as-of", "2026-12-12")
        self.assertEqual(code, 0)
        self.assertIn("no quotes yet", out)
        self.assertFalse(os.path.exists(empty))

    def test_report_is_read_only(self):
        with open(self.path, "rb") as fh:
            before = fh.read()
        self.r("report", "--as-of", "2026-12-12")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)

    def test_unknown_installer_filter(self):
        code, _, err = self.r("report", "Ghost", "--as-of", "2026-12-12")
        self.assertEqual(code, 2)
        self.assertIn("no quote from", err)

    def test_pipe_already_covered_is_not_charged(self):
        self.r("site", "--pipe", "2")
        _, out, _ = self.r("report", "Cool Air", "--as-of", "2026-12-12")
        self.assertIn("  cool-air: Rs 2100.00", out)
        self.assertIn("base Rs 1500.00, floor 2 x Rs 300.00 = Rs 600.00", out)


class Durability(Base):
    def test_failed_write_keeps_old_file(self):
        self.r("site", "--pipe", "6")
        with open(self.path, "rb") as fh:
            before = fh.read()
        with mock.patch("os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                run(self.path, "quote", "X", "--base", "100", "--on", "2026-12-10")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        leftovers = [n for n in os.listdir(self.dir.name) if n.startswith(".ac-quote-book-")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file(self):
        with open(self.path, "w") as fh:
            fh.write("{not json")
        code, _, err = self.r("report", "--as-of", "2026-12-12")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_store_shape(self):
        self.r("site", "--pipe", "6", "--floor", "3")
        self.r("quote", "Cool Air", "--base", "1500", "--on", "2026-12-10")
        with open(self.path) as fh:
            data = json.load(fh)
        self.assertEqual(data["quotes"]["cool-air"]["base"], 150000)
        self.assertEqual(data["site"]["pipe_metres"], 6)

    def test_missing_required_arg_exit_2(self):
        self.assertEqual(self.r("quote", "X")[0], 2)


if __name__ == "__main__":
    unittest.main()
