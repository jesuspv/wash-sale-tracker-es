import lots as lots_lib
import wash as wash_lib

import os
import sys
from functools import cmp_to_key


def run_test(infile, outfile):
    """Runs a single test.

    Args:
        infile: Input filename.
        outfile: Expected output filename.
    Returns:
        True if it passed.
    """
    lots = lots_lib.Lots.create_from_csv_data(open(infile))
    wash_lib.wash_all_lots(lots)
    expected = lots_lib.Lots.create_from_csv_data(open(outfile))
    lots.sort(key=cmp_to_key(lots_lib.Lot.cmp_by_buy_date))
    expected.sort(key=cmp_to_key(lots_lib.Lot.cmp_by_buy_date))
    if not lots.contents_equal(expected):
        print('Test failed: {}'.format(infile))
        print('Got result:')
        lots.do_print()
        print('Expected:')
        expected.do_print()
        print('\n\n')
        return False
    print("Test passed: {}".format(infile))
    return True


def main():
    tests_dir = os.path.join(os.getcwd(), 'tests')
    tests = [name
             for name in os.listdir(tests_dir)
             if name.endswith('.csv') and not name.endswith('_out.csv')]
    results = [run_test(os.path.join(tests_dir, test),
                        os.path.join(tests_dir,
                                     test.rsplit('.', 1)[0] + "_out.csv"))
               for test in tests]
    sys.exit(not all(results))

if __name__ == "__main__":
  main()
