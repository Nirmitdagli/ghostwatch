"""Plain-text / markdown report for scored boards."""
from .signals import STALE, company_rate


def render(scored_by_board, min_score=STALE):
    lines = ["# ghostwatch report", "", "## Company ghost rate", "",
             "| Board | Jobs | Likely ghost | Evergreen | Stale |", "|---|---|---|---|---|"]
    for (source, board), scored in sorted(scored_by_board.items()):
        r = company_rate(scored)
        lines.append("| %s (%s) | %d | %d (%.1f%%) | %d (%.1f%%) | %d (%.1f%%) |" % (
            board, source, r["jobs"], r["ghost"], r["ghost_pct"], r["evergreen"], r["evergreen_pct"],
            r["stale"], r["stale_pct"]))
    lines += ["", "## Flagged postings (score >= %d)" % min_score, ""]
    seen_copies = set()
    flagged = [(s["score"], key, s) for key, scored in scored_by_board.items()
               for s in scored.values() if s["score"] >= min_score or s.get("label") == "evergreen"]
    for score, (source, board), s in sorted(flagged, key=lambda x: -x[0]):
        j = s["job"]
        copy_key = (board, j["title"])
        if copy_key in seen_copies:
            continue  # multi-location copies are shown once
        seen_copies.add(copy_key)
        lines.append("- **%d** [%s] %s, %s (%s)" % (score, s["label"], j["title"], j["location"], board))
        for reason in s["reasons"]:
            lines.append("    - " + reason)
        if j.get("url"):
            lines.append("    - " + j["url"])
    if not flagged:
        lines.append("Nothing above the threshold.")
    return "\n".join(lines) + "\n"
