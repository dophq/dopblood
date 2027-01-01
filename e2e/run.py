"""Runs the end-to-end tests side by side. Names as arguments pick some, such as `Retry` or `test_401`.

Each test has its own folder, server and environment, and the timeout tests mostly wait, so
running them together takes about as long as the slowest one.
"""

import concurrent.futures
import os
import sys
import unittest

WORKERS = 8


def all_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from all_tests(item)
        else:
            yield item


def run_one(test):
    result = unittest.TestResult()
    test.run(result)
    return test, result


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    tests = list(all_tests(unittest.defaultTestLoader.discover(here)))
    picked = [test for test in tests if not sys.argv[1:] or any(word in test.id() for word in sys.argv[1:])]
    if not picked:
        sys.exit("No test matches.")
    # The longest tests first, so they don't start when the rest is done.
    picked.sort(key=lambda test: "test_network" not in test.id())
    failed = skipped = 0
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        for test, result in pool.map(run_one, picked):
            for _, trace in result.failures + result.errors:
                failed += 1
                print(f"FAIL {test.id()}\n{trace}")
            for _, reason in result.skipped:
                skipped += 1
                print(f"skip {test.id()}: {reason}")
    print(f"{len(picked)} tests, {failed} failures, {skipped} skipped")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
