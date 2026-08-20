"""Demo: roda extracao + scoring em posts representativos."""

from h0.extract import extract_with_metadata
from h0.score import score_post

POSTS = [
    {
        "sub": "r/SecurityAnalysis",
        "title": "CELH deep dive: distribution inflection is being underpriced",
        "body": """
        Been digging into Celsius Holdings for three weeks. Revenue grew 108%
        year over year to $653.6M, and gross margin expanded from 41.4% to
        48.9% as they moved off the old co-packer arrangement.

        The thesis rests on the Pepsi distribution agreement. Same-store
        velocity in convenience is up 62% since the transition. Market share
        in energy went from 3.2% to 10.5% in 24 months, mostly taken from
        Monster's lower-priced SKUs.

        Valuation is the hard part. At 12.4x EV/Sales it is not cheap, but
        the unit economics have changed structurally: contribution margin per
        case is now $4.10 versus $2.30 pre-transition. If they hold 60%
        revenue CAGR for two more years the multiple compresses on its own.

        Risks: customer concentration with Pepsi is 60%+ of revenue, insider
        ownership has been selling, and the international segment is still
        losing money. Full 10-K here: https://www.sec.gov/edgar/browse
        """,
    },
    {
        "sub": "r/wallstreetbets",
        "title": "GME SQUEEZE INCOMING 🚀🚀 LOADING UP ON FDs",
        "body": """
        Short interest still above 20% and the float is locked up by apes.
        Gamma ramp at 25c is insane, MM has to hedge. Diamond hands only.
        This is going to the moon, hedgies are done. YOLO'd my whole account
        into weekly calls. 🚀🚀🚀💎🙌 LFG
        """,
    },
    {
        "sub": "r/investing",
        "title": "Thoughts on ASML?",
        "body": "Anyone have a view? It looks expensive but I like the moat.",
    },
    {
        "sub": "r/stocks",
        "title": "IT IS ALL GOING UP SO BUY NOW AND HOLD ON",
        "body": "ALL of my positions are green. A very good day. GO GO GO",
    },
]


def main() -> None:
    for p in POSTS:
        s = score_post(p["title"], p["body"])
        mentions = extract_with_metadata(p["title"] + "\n" + p["body"])

        print("=" * 72)
        print(f"[{p['sub']}] {p['title'][:58]}")
        print(
            f"  label={s.label:<14} research={s.research_score:>7.2f}  "
            f"fund={s.fundamentals_score:>5.2f}  press={s.pressure_score:>5.2f}  "
            f"effort={s.effort_score:>5.2f}"
        )
        print(
            f"  words={s.word_count:<5} fin_nums={s.financial_numbers:<3} "
            f"sec_link={s.has_sec_link!s:<5} emoji={s.emoji_count}"
        )
        if not mentions:
            print("  tickers: (nenhum)")
        for m in mentions:
            cap = f"${m['market_cap']/1e9:.1f}B" if m["market_cap"] else "n/d"
            small = "small-cap" if m["is_small_cap"] else ""
            print(
                f"  -> {m['symbol']:<6} {m['confidence']:<6} x{m['count']}  "
                f"{cap:<9} {small:<10} {m['name'][:34]}"
            )
    print("=" * 72)


if __name__ == "__main__":
    main()
