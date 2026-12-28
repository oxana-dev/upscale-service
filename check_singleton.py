import time

import upscale as up


def main():
    # Before first call: no scaler cached
    assert up._scaler is None, "scaler should be lazy before first call"

    t0 = time.perf_counter()
    up.upscale("lama_300px.png", "out_a.png")
    first = time.perf_counter() - t0

    # After first call: scaler is cached
    assert up._scaler is not None, "scaler must be cached after first call"
    scaler_id = id(up._scaler)

    t0 = time.perf_counter()
    up.upscale("lama_300px.png", "out_b.png")
    second = time.perf_counter() - t0

    # Same object reused (no re-read)
    assert id(up._scaler) == scaler_id, "scaler instance was recreated"

    print(f"first={first:.3f}s  second={second:.3f}s")
    assert second < first, "second call should be faster (model reused)"
    print("OK: model loaded once")


if __name__ == "__main__":
    main()