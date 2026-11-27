"""Check the online sufficient catch guard under positive round-toward-zero storage."""
import numpy as np


def store_positive(x):
    rounded = x.astype(np.float16)
    down = np.nextafter(rounded, np.float16(0))
    return np.where(rounded.astype(np.float32) > x, down, rounded)


def main():
    words = np.arange(0x3c00, dtype=np.uint16)  # every positive-sign half below one, including zero
    v = words.view(np.float16).astype(np.float32)
    successor = (words+1).view(np.float16).astype(np.float32)
    last = np.nextafter(successor, np.float32(0))
    # Every binary32 input in [v,successor) truncates to this stored fast value.
    np.testing.assert_array_equal(store_positive(v).view(np.uint16), words)
    np.testing.assert_array_equal(store_positive(last).view(np.uint16), words)
    low, high = store_positive(v/np.float32(2)), store_positive(last/np.float32(2))
    admit = (words >= 0x0800) | ((words & 1) == 0)
    exact = (low == high) & (low.astype(np.float32) == v/np.float32(2))
    np.testing.assert_array_equal(exact, admit)
    print(f"{int(admit.sum())}/{len(words)} satisfy the exact half-scale induction under truncation")


if __name__ == "__main__":
    main()
