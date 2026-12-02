#!/usr/bin/env python3
"""
Offline check of the scorecard's per-ad spend read and of the constants it copies from
the webinar dashboard. No network, no keys. deploy/deploy.sh runs it before publishing.

    python3 selftest.py

1. spend_by_ad(): Meta zeroed hourly spend from 21:00 Pacific on 2026-11-14 while
   answering 200 (and day-level spend on 2026-10-21). The function reads both and makes
   up the shortfall per ad per day; each failure is fed in as a fixture here.
2. pullkit.py says of its constants "change a cycle boundary or the funnel id there,
   change it here too". That was a rule nobody checked. Where the dashboard folder is
   present (this machine, not the Actions copy) they are compared.
"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import track  # noqa: E402

pull = track.pull
TZ = pull.ACCOUNT_TZ
FAILS = []


def check(name, got, want):
    ok = abs(got - want) < 0.005 if isinstance(want, float) else got == want
    print(f"  {'ok  ' if ok else 'FAIL'} {name}: {got}" + ("" if ok else f"  (wanted {want})"))
    if not ok:
        FAILS.append(name)


def hours(ad, day, per_hour, zero_from=24):
    return [{"ad_id": ad, "date_start": day, "spend": str(0 if h >= zero_from else per_hour),
             "hourly_stats_aggregated_by_advertiser_time_zone": f"{h:02d}:00:00 - {h:02d}:59:59"}
            for h in range(24)]


def day(ad, d, spend):
    return {"ad_id": ad, "date_start": d, "spend": str(spend)}


def use(hourly, days):
    pull.get_all = lambda path, params: hourly if "breakdowns" in params else days


def at(d, hour):
    y, m, dd = map(int, d.split("-"))
    return datetime(y, m, dd, hour, tzinfo=TZ)


def main():
    A, B = "2026-03-02", "2026-03-03"
    now = datetime(2026, 3, 10, tzinfo=TZ)
    with tempfile.TemporaryDirectory() as tmp:
        track.DATA = Path(tmp)

        def run(o, c):
            for f in Path(tmp).glob("spend_*.json"):
                f.unlink()                       # never let one case read another's cache
            return track.spend_by_ad(o, c, now)

        print("healthy: hourly and day rows agree")
        use(hours("a1", A, 10) + hours("a2", A, 1) + hours("a1", B, 10),
            [day("a1", A, 240), day("a2", A, 24), day("a1", B, 240)])
        s = run(at(A, 0), at(B, 0) + timedelta(days=1))
        check("ad a1 two whole days", s.get("a1"), 480.0)
        check("ad a2", s.get("a2"), 24.0)
        s = run(at(A, 10), at(B, 10))
        check("noon-to-noon cut", s.get("a1"), 240.0)

        print("hourly zeroed from 21:00 on A and all of B (2026-11-14)")
        use(hours("a1", A, 10, zero_from=21) + hours("a1", B, 10, zero_from=0)
            + hours("a2", A, 1, zero_from=21),
            [day("a1", A, 240), day("a1", B, 240), day("a2", A, 24)])
        s = run(at(A, 0), at(B, 0) + timedelta(days=1))
        check("whole days are exact", s.get("a1"), 480.0)
        check("small ad recovered too", s.get("a2"), 24.0)
        s = run(at(A, 10), at(B, 0) + timedelta(days=1))
        check("boundary day split by hours", s.get("a1"), 110 + 30 * 14 / 24 + 240)

        print("day-level zeroed (2026-10-21)")
        use(hours("a1", A, 10), [day("a1", A, 0)])
        s = run(at(A, 0), at(B, 0))
        check("hourly carries it", s.get("a1"), 240.0)

        print("an ad only the day rows know about")
        use([], [day("a9", A, 50)])
        s = run(at(A, 0), at(B, 0))
        check("not dropped", s.get("a9"), 50.0)

    dash = HERE.parent / "2026-08-12 - Webinar Dashboard"
    if (dash / "pull.py").exists():
        print("constants match the webinar dashboard's pull.py")
        sys.path.insert(0, str(dash))
        import pull as dpull  # noqa: E402
        for name in ("ACCOUNT", "CAMPAIGN_MATCH", "GHL_LOCATION", "GHL_WEBINAR_FUNNEL", "API"):
            check(name, getattr(pull, name), getattr(dpull, name))
        check("ACCOUNT_TZ", str(pull.ACCOUNT_TZ), str(dpull.ACCOUNT_TZ))
        check("WEEK_TZ", str(pull.WEEK_TZ), str(dpull.WEEK_TZ))
        check("WEEK_EARLY_OPENS", pull.WEEK_EARLY_OPENS, dpull.WEEK_EARLY_OPENS)
    else:
        print("constants: dashboard folder not here, skipped")

    if FAILS:
        print(f"\nFAILED: {len(FAILS)} check(s): {', '.join(FAILS)}")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
