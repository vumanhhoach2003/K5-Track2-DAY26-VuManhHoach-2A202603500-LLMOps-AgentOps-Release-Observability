"""Test cho StickyRouter (Bonus B1)."""

from lab.canary import StickyRouter


def _find_session_in_bucket_range(router: StickyRouter, low: int, high: int) -> str:
    i = 0
    while True:
        sid = f"s-{i}"
        if low <= router.bucket(sid) < high:
            return sid
        i += 1


def test_sticky_session_does_not_flip_when_percent_increases():
    router = StickyRouter()
    sid = _find_session_in_bucket_range(router, 5, 25)

    router.set_percent(5)
    assert router.assign(sid) == "stable"

    # Tăng tỉ lệ canary 5% -> 25% -> 50%: session đang mở vẫn phải giữ nguyên cohort "stable".
    router.set_percent(25)
    assert router.assign(sid) == "stable"
    router.set_percent(50)
    assert router.assign(sid) == "stable"


def test_sticky_canary_stays_canary_when_percent_drops_until_end():
    router = StickyRouter()
    sid = _find_session_in_bucket_range(router, 0, 25)

    router.set_percent(25)
    assert router.assign(sid) == "canary"

    router.set_percent(0)
    assert router.assign(sid) == "canary"

    router.end_session(sid)
    assert router.assign(sid) == "stable"


def test_abort_routes_new_sessions_to_stable_and_returns_sorted_canary_list():
    router = StickyRouter()
    router.set_percent(50)

    canary_sids = []
    stable_sids = []
    for i in range(40):
        sid = f"sess-{i:02d}"
        cohort = router.assign(sid)
        if cohort == "canary":
            canary_sids.append(sid)
        else:
            stable_sids.append(sid)

    assert canary_sids and stable_sids
    draining = router.abort()
    assert router.aborted is True
    assert router.canary_percent == 0
    assert draining == sorted(canary_sids)

    # Session canary cũ vẫn giữ canary trong lúc drain
    for sid in draining:
        assert router.assign(sid) == "canary"

    # Session mới (kể cả có bucket < 50) phải đi vào stable sau khi abort
    new_low_bucket_sid = _find_session_in_bucket_range(router, 0, 25)
    if new_low_bucket_sid not in router.assignments:
        assert router.assign(new_low_bucket_sid) == "stable"
    else:
        j = 1000
        while True:
            cand = f"new-{j}"
            if cand not in router.assignments and router.bucket(cand) < 25:
                assert router.assign(cand) == "stable"
                break
            j += 1
