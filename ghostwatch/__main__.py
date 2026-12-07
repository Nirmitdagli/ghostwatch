"""ghostwatch CLI.

  python -m ghostwatch demo                      run on synthetic data (no network)
  python -m ghostwatch collect [--boards F]      save today's snapshot of every board in boards.txt
  python -m ghostwatch analyze [--out F]         score current postings from saved snapshots
  python -m ghostwatch eval --labels F           precision/recall vs your labels
  python -m ghostwatch audit MATCHES.csv [--out F]  check matches: closed? date right? apply link legit?
  python -m ghostwatch export [--out-dir D]      boards.json + flagged.json for the dashboard
  python -m ghostwatch site [--out F]            static HTML report (GitHub Pages)
"""
import argparse
import sys
from datetime import date

from . import audit, demo, evaluate, export, report, signals, site, sources, store


def _score_all(hist, today=None, names=None):
    names = names if names is not None else store.read_board_names()
    return {key: signals.score_board(h, today, names.get(key[1], key[1])) for key, h in hist.items()}


def _write(text, out):
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print("wrote", out)
    else:
        print(text)


def main(argv=None):
    p = argparse.ArgumentParser(prog="ghostwatch")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo")
    c = sub.add_parser("collect"); c.add_argument("--boards", default="boards.txt"); c.add_argument("--root", default=store.DEFAULT_DIR)
    a = sub.add_parser("analyze"); a.add_argument("--root", default=store.DEFAULT_DIR); a.add_argument("--out")
    e = sub.add_parser("eval"); e.add_argument("--labels", required=True); e.add_argument("--root", default=store.DEFAULT_DIR)
    u = sub.add_parser("audit"); u.add_argument("csv"); u.add_argument("--out")
    w = sub.add_parser("site"); w.add_argument("--root", default=store.DEFAULT_DIR); w.add_argument("--out", default="site/index.html")
    r = sub.add_parser("readme"); r.add_argument("--root", default=store.DEFAULT_DIR); r.add_argument("--file", default="README.md")
    x = sub.add_parser("export"); x.add_argument("--root", default=store.DEFAULT_DIR); x.add_argument("--out-dir", default="dashboard")
    args = p.parse_args(argv)

    if args.cmd == "demo":
        scored = _score_all(demo.history(), demo.TODAY.isoformat(), {})
        print(report.render(scored))
        print("## Eval vs the demo's own labels (flagged = score >= 25)\n")
        print("Synthetic data with labels written for it: this checks the code runs, it is NOT evidence\n"
              "of accuracy. Real numbers come from `eval --labels` on postings you labeled yourself.\n")
        print(evaluate.evaluate(scored, demo.LABELS))
        print()
        print(audit.render(audit.audit_rows(demo.AUDIT_ROWS, get=demo.fake_get)))
        return 0

    if args.cmd == "collect":
        today, failures = date.today().isoformat(), 0
        boards = store.read_boards(args.boards)
        for source, board in boards:
            try:
                jobs = sources.fetch_board(source, board)
                store.save_snapshot(today, source, board, jobs, args.root)
                print("%-10s %-30s %4d jobs" % (source, board, len(jobs)))
            except Exception as ex:  # keep going; one bad board shouldn't stop the run
                failures += 1
                print("%-10s %-30s FAILED: %s" % (source, board, ex), file=sys.stderr)
        return 1 if failures and failures == len(boards) else 0

    if args.cmd == "analyze":
        _write(report.render(_score_all(store.load_history(args.root))), args.out)
        return 0

    if args.cmd == "eval":
        print(evaluate.evaluate(_score_all(store.load_history(args.root)), evaluate.read_labels(args.labels)))
        return 0

    if args.cmd == "site":
        import os
        hist = store.load_history(args.root)
        if not hist:
            print("no snapshots under", args.root, file=sys.stderr)
            return 1
        days = sorted({d for h in hist.values() for d, _ in h})
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(site.render_site(_score_all(hist), days[-1], len(days), store.read_board_names()))
        print("wrote", args.out)
        return 0

    if args.cmd == "readme":
        from . import readme
        hist = store.load_history(args.root)
        if not hist:
            print("no snapshots under", args.root, file=sys.stderr)
            return 1
        days = sorted({d for h in hist.values() for d, _ in h})
        names = store.read_board_names()
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
        new = readme.update_readme(text, readme.stats_blocks(_score_all(hist, names=names), days[-1], names))
        with open(args.file, "w", encoding="utf-8") as f:
            f.write(new)
        print("updated" if new != text else "unchanged", args.file)
        return 0

    if args.cmd == "export":
        hist = store.load_history(args.root)
        if not hist:
            print("no snapshots under", args.root, file=sys.stderr)
            return 1
        days = sorted({d for h in hist.values() for d, _ in h})
        for path in export.export(_score_all(hist), args.out_dir, days[-1], len(days)):
            print("wrote", path)
        return 0

    if args.cmd == "audit":
        _write(audit.render(audit.audit_rows(audit.read_csv(args.csv))), args.out)
        return 0


if __name__ == "__main__":
    sys.exit(main())
