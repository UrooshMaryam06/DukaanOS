"""DukaanOS Master Test Runner."""
import unittest
import sys
import os

tests_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.abspath(os.path.join(tests_dir, ".."))
sys.path.insert(0, backend_dir)

if __name__ == "__main__":
    print("=" * 65)
    print("🚀 Running DukaanOS Comprehensive Verification Suite")
    print("=" * 65)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=backend_dir)

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 65)
    if result.wasSuccessful():
        print(f"✅ ALL {result.testsRun} TESTS PASSED SUCCESSFULLY!")
        print("=" * 65)
        sys.exit(0)
    else:
        print(f"❌ TEST SUITE FAILED: {len(result.failures)} failures, {len(result.errors)} errors")
        print("=" * 65)
        sys.exit(1)
