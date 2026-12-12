#!/usr/bin/env python3
"""ac-quote-book: compare AC installation quotes on your own flat.

"Installation Rs 999" is not the price. The copper pipe, the floor, the stand
and the gas top-up arrive later. This keeps the site facts once (pipe run in
metres, floor), then records each installer's quote as the parts it is made
of, and works out what each one actually costs for your flat. A quote that
does not state a pipe or floor rate is marked incomplete, because its total
will grow.

Zero dependencies, Python 3.9+. Data is one JSON file, replaced atomically.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from decimal import Decimal, InvalidOperation

DEFAULT_FILE = "ac-quote-book.json"


class BookError(Exception):
    pass


def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise BookError("bad date %r, use YYYY-MM-DD" % text)


def parse_amount(text):
    """Rupee amount to integer paise. Rejects negatives and >2 decimals."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise BookError("bad amount %r" % text)
    if not value.is_finite() or value < 0:
        raise BookError("amount must be zero or more: %r" % text)
    paise = value * 100
    if paise != paise.to_integral_value():
        raise BookError("amount has more than 2 decimals: %r" % text)
    return int(paise)


def parse_metres(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise BookError("bad metre count %r" % text)
    if not value.is_finite() or value < 0:
        raise BookError("metres must be zero or more")
    if value != value.to_integral_value():
        raise BookError("metres must be a whole number")
    return int(value)


def parse_whole(text, label):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise BookError("bad %s %r, use a whole number" % (label, text))
    if value < 0:
        raise BookError("%s must be zero or more" % label)
    return value


def fmt_amount(paise):
    sign = "-" if paise < 0 else ""
    paise = abs(paise)
    return "Rs %s%d.%02d" % (sign, paise // 100, paise % 100)


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise BookError("name needs letters or digits")
    return s


def parse_extra(text):
    if "=" not in text:
        raise BookError("extra %r needs LABEL=AMOUNT" % text)
    label, amount = text.rsplit("=", 1)
    label = label.strip()
    if not label:
        raise BookError("extra %r has no label" % text)
    return {"label": label, "amount": parse_amount(amount.strip())}


def load(path):
    if not os.path.exists(path):
        return {"site": {"pipe_metres": 0, "floor": 0}, "quotes": {}}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise BookError("cannot read %s: %s" % (path, exc))
    if not isinstance(data, dict) or "site" not in data or "quotes" not in data:
        raise BookError("%s is not an ac-quote-book file" % path)
    return data


def save(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".ac-quote-book-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def cmd_site(data, args):
    if args.pipe is not None:
        data["site"]["pipe_metres"] = parse_metres(args.pipe)
    if args.floor is not None:
        data["site"]["floor"] = parse_whole(args.floor, "floor")
    print("site: copper pipe %d m, floor %d"
          % (data["site"]["pipe_metres"], data["site"]["floor"]))


def cmd_quote(data, args):
    key = slug(args.name)
    if key in data["quotes"]:
        raise BookError("quote from %r already exists" % key)
    site = data["site"]
    base = parse_amount(args.base)
    pipe_per_m = parse_amount(args.pipe_per_m) if args.pipe_per_m is not None else None
    pipe_included = parse_metres(args.pipe_included) if args.pipe_included is not None else 0
    floor_per_floor = (parse_amount(args.floor_per_floor)
                       if args.floor_per_floor is not None else None)
    floor_from = parse_whole(args.floor_from, "floor_from") if args.floor_from is not None else 0
    data["quotes"][key] = {
        "name": args.name,
        "on": parse_date(args.on).isoformat(),
        "base": base,
        "pipe_per_m": pipe_per_m,
        "pipe_included": pipe_included,
        "floor_per_floor": floor_per_floor,
        "floor_from": floor_from,
        "stand": parse_amount(args.stand) if args.stand is not None else None,
        "stabilizer": parse_amount(args.stabilizer) if args.stabilizer is not None else None,
        "gas": parse_amount(args.gas) if args.gas is not None else None,
        "extras": [parse_extra(t) for t in (args.extra or [])],
        "note": args.note or "",
    }
    totals = price_quote(data["quotes"][key], site)
    print("quote %s: %s on %s, total for this flat %s%s"
          % (key, args.name, data["quotes"][key]["on"], fmt_amount(totals["total"]),
             " (incomplete)" if totals["gaps"] else ""))


def price_quote(quote, site):
    """Price one quote against the site. Returns parts, total and gaps."""
    pipe_needed = max(0, site["pipe_metres"] - quote["pipe_included"])
    floor_needed = max(0, site["floor"] - quote["floor_from"])
    gaps = []
    pipe_charge = 0
    if pipe_needed:
        if quote["pipe_per_m"] is None:
            gaps.append("NO PIPE RATE for the %d m beyond the %d m included"
                        % (pipe_needed, quote["pipe_included"]))
        else:
            pipe_charge = pipe_needed * quote["pipe_per_m"]
    floor_charge = 0
    if floor_needed:
        if quote["floor_per_floor"] is None:
            gaps.append("NO FLOOR CHARGE for %d floor(s) above %d"
                        % (floor_needed, quote["floor_from"]))
        else:
            floor_charge = floor_needed * quote["floor_per_floor"]
    stand = quote["stand"] or 0
    stabilizer = quote["stabilizer"] or 0
    gas = quote["gas"] or 0
    extras = sum(e["amount"] for e in quote["extras"])
    total = quote["base"] + pipe_charge + floor_charge + stand + stabilizer + gas + extras
    return {
        "pipe_needed": pipe_needed,
        "pipe_charge": pipe_charge,
        "floor_needed": floor_needed,
        "floor_charge": floor_charge,
        "stand": stand,
        "stabilizer": stabilizer,
        "gas": gas,
        "extras": extras,
        "total": total,
        "gaps": gaps,
    }


def parts_text(quote, priced):
    parts = ["base %s" % fmt_amount(quote["base"])]
    if priced["pipe_charge"]:
        parts.append("pipe %d m x %s = %s" % (priced["pipe_needed"],
                                              fmt_amount(quote["pipe_per_m"]),
                                              fmt_amount(priced["pipe_charge"])))
    if priced["floor_charge"]:
        parts.append("floor %d x %s = %s" % (priced["floor_needed"],
                                             fmt_amount(quote["floor_per_floor"]),
                                             fmt_amount(priced["floor_charge"])))
    for label, amount in (("stand", priced["stand"]), ("stabilizer", priced["stabilizer"]),
                          ("gas top-up", priced["gas"])):
        if amount:
            parts.append("%s %s" % (label, fmt_amount(amount)))
    for extra in quote["extras"]:
        parts.append("%s %s" % (extra["label"], fmt_amount(extra["amount"])))
    return ", ".join(parts)


def cmd_report(data, args):
    as_of = parse_date(args.as_of)
    site = data["site"]
    keys = [k for k in sorted(data["quotes"])
            if parse_date(data["quotes"][k]["on"]) <= as_of]
    if args.installer:
        wanted = slug(args.installer)
        if wanted not in data["quotes"]:
            raise BookError("no quote from %r" % args.installer)
        keys = [k for k in keys if k == wanted]
    print("ac-quote-book report as of %s" % as_of.isoformat())
    print("site: copper pipe %d m, floor %d" % (site["pipe_metres"], site["floor"]))
    print("Only what you logged is counted. Prices are the installers' own; this is not a quote.")
    if not keys:
        print("no quotes yet")
        return
    priced = [(k, data["quotes"][k], price_quote(data["quotes"][k], site)) for k in keys]
    complete = sorted([p for p in priced if not p[2]["gaps"]], key=lambda p: p[2]["total"])
    incomplete = sorted([p for p in priced if p[2]["gaps"]], key=lambda p: p[2]["total"])
    print("")
    if complete:
        print("complete quotes, cheapest first:")
        for key, quote, parts in complete:
            print("  %s: %s" % (key, fmt_amount(parts["total"])))
            print("    %s" % parts_text(quote, parts))
            if quote["note"]:
                print("    note: %s" % quote["note"])
    else:
        print("complete quotes: none yet")
    if incomplete:
        print("")
        print("incomplete, the total will grow:")
        for key, quote, parts in incomplete:
            print("  %s: %s logged so far" % (key, fmt_amount(parts["total"])))
            print("    %s" % parts_text(quote, parts))
            for gap in parts["gaps"]:
                print("    ! %s" % gap)
    if len(complete) > 1:
        low = complete[0][2]["total"]
        high = complete[-1][2]["total"]
        print("")
        print("spread among complete quotes: %s to %s, difference %s"
              % (fmt_amount(low), fmt_amount(high), fmt_amount(high - low)))
        print("over the cheapest: %s"
              % ", ".join("%s %s" % (k, fmt_amount(p["total"] - low))
                          for k, q, p in complete[1:]))
    elif complete:
        print("")
        print("only one complete quote logged, so there is nothing to compare yet")


def build_parser():
    p = argparse.ArgumentParser(prog="ac_quote_book.py",
                                description="Compare AC installation quotes on your own flat.")
    p.add_argument("--file", default=DEFAULT_FILE, help="data file (default %s)" % DEFAULT_FILE)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("site", help="set the flat's pipe run and floor")
    s.add_argument("--pipe", help="copper pipe run needed, in whole metres")
    s.add_argument("--floor", help="floor number of the flat, ground floor is 0")

    q = sub.add_parser("quote", help="record one installer's quote")
    q.add_argument("name")
    q.add_argument("--base", required=True, help="the installation charge they quote")
    q.add_argument("--on", required=True, help="date the quote was given YYYY-MM-DD")
    q.add_argument("--pipe-per-m", help="charge per metre of copper pipe")
    q.add_argument("--pipe-included", help="metres of pipe included in the base charge")
    q.add_argument("--floor-per-floor", help="charge per floor")
    q.add_argument("--floor-from", help="floors up to this one are not charged")
    q.add_argument("--stand", help="charge for the outdoor stand")
    q.add_argument("--stabilizer", help="charge for a stabilizer")
    q.add_argument("--gas", help="charge for a gas top-up")
    q.add_argument("--extra", action="append", help="LABEL=AMOUNT, repeatable")
    q.add_argument("--note")

    r = sub.add_parser("report", help="compare the quotes for this flat")
    r.add_argument("installer", nargs="?", help="only this installer")
    r.add_argument("--as-of", required=True, help="date YYYY-MM-DD")
    return p


HANDLERS = {
    "site": cmd_site,
    "quote": cmd_quote,
    "report": cmd_report,
}


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        data = load(args.file)
        HANDLERS[args.command](data, args)
        if args.command in ("site", "quote"):
            save(args.file, data)
    except BookError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
