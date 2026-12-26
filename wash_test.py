import datetime
import unittest

import lots as lots_lib
import wash


def trade(buys, sells):
    """Builds the lots of a history of trades, matched first in, first out.

    Args:
        buys: A list of (date, number of shares, price in EUR), oldest first.
        sells: Same.
    """
    lots = []
    pending = [[datetime.date.fromisoformat(d), n, price, str(i)]
               for i, (d, n, price) in enumerate(buys)]

    def take(num_shares, sell_date, sell_price):
        while num_shares:
            buy_date, held, price, buy_lot = pending[0]
            n = min(held, num_shares)
            lots.append(lots_lib.Lot(
                n, 'ABC', '', buy_date, buy_date, round(n * price * 100),
                round(n * price * 100), sell_date,
                round(n * sell_price * 100), '', 0, '', buy_lot, [], False,
                False))
            num_shares -= n
            pending[0][1] -= n
            if not pending[0][1]:
                pending.pop(0)

    for d, n, price in sells:
        take(n, datetime.date.fromisoformat(d), price)
    take(sum(p[1] for p in pending), None, 0)
    return lots_lib.Lots(lots)


class TestWash(unittest.TestCase):

    def check(self, buys, sells, blocked, released=None, pending=None):
        """Washes a history and checks its amounts, in EUR.

        Args:
            blocked: A dict from sale date to its own loss that is blocked.
            released: A dict from sale date to the older losses it releases.
            pending: The losses that unsold shares still carry. By default,
                all the blocked ones that were not released.
        """
        released = released or {}
        if pending is None:
            pending = sum(blocked.values()) - sum(released.values())
        lots = trade(buys, sells)
        real = sum(l.proceeds - l.basis for l in lots if l.sell_date)
        wash.wash_all_lots(lots)

        got_blocked, got_released, got_pending = {}, {}, 0
        for lot in lots:
            carried = -sum(loss for _, loss in lot.washes) / 100
            day = str(lot.sell_date)
            if not lot.sell_date:
                got_pending += carried
            elif lot.adjustment_code == 'W':
                got_blocked[day] = got_blocked.get(day, 0) + lot.adjustment / 100
            elif carried:
                got_released[day] = got_released.get(day, 0) + carried
        got_blocked = {d: v for d, v in got_blocked.items() if v}

        cents = lambda amounts: {d: round(v, 2) for d, v in amounts.items()}
        self.assertEqual(cents(got_blocked), cents(blocked))
        self.assertEqual(cents(got_released), cents(released))
        self.assertAlmostEqual(got_pending, pending, 2)
        self.assertEqual(
            real, sum(l.proceeds - l.basis for l in lots if l.sell_date))

    # DGT V0913-08, section 1, 1st phase, A: purchases before the sale.

    def test_v0913_08_no_shares_left(self):
        self.check([('2015-02-01', 10, 100), ('2015-04-01', 10, 90)],
                   [('2015-05-15', 20, 80)], blocked={})

    def test_v0913_08_as_many_left_as_bought(self):
        self.check([('2015-02-01', 10, 100), ('2015-04-01', 10, 90)],
                   [('2015-05-15', 10, 80)], blocked={'2015-05-15': 200})

    def test_v0913_08_fewer_left_than_bought(self):
        # 5 shares are blocked: the newest ones sold (section 2), at 90.
        self.check([('2015-02-01', 10, 100), ('2015-04-01', 10, 90)],
                   [('2015-05-15', 15, 80)], blocked={'2015-05-15': 50})

    def test_v0913_08_single_purchase_all_sold(self):
        self.check([('2015-03-01', 10, 100)], [('2015-04-01', 10, 90)],
                   blocked={})

    def test_v0913_08_single_purchase_half_sold(self):
        self.check([('2015-03-01', 10, 100)], [('2015-04-01', 5, 90)],
                   blocked={})

    # DGT V0913-08, section 1, 1st phase, B: purchases on both sides.

    def test_v0913_08_purchases_before_and_after(self):
        # 10 shares are blocked: 5 left and 5 bought later. The newest ones sold
        # were bought at 85 (section 2).
        self.check([('2015-01-01', 100, 100), ('2015-03-01', 10, 100),
                    ('2015-04-01', 15, 85), ('2015-04-16', 5, 81)],
                   [('2015-04-15', 120, 80)], blocked={'2015-04-15': 50})

    # DGT V0913-08, section 1, 2nd phase, with the amounts of section 2.

    def test_v0913_08_release(self):
        # The ruling leaves out the price of 5 April: any will do.
        self.check([('2015-01-01', 105, 950), ('2015-02-10', 900, 1000),
                    ('2015-03-01', 950, 990), ('2015-03-10', 15, 980),
                    ('2015-04-05', 30, 900), ('2015-04-16', 10, 820)],
                   [('2015-02-15', 1005, 850), ('2015-04-01', 965, 950)],
                   blocked={'2015-02-15': 144500, '2015-04-01': 38450 - 38150},
                   released={'2015-04-01': 138500})

    # DGT V0248-18. Prices are made up to give the loss of the ruling, and gains.

    def test_v0248_18_gains_do_not_release(self):
        self.check([('2016-10-07', 5000, 10), ('2017-02-15', 2000, 9),
                    ('2017-03-18', 5000, 9), ('2017-03-31', 3000, 9),
                    ('2017-05-28', 4000, 9)],
                   [('2017-02-16', 2000, 9.6), ('2017-04-25', 3000, 11),
                    ('2017-04-28', 2000, 11), ('2017-05-29', 3000, 11)],
                   blocked={'2017-02-16': 800})

    # Losses are released share by share, oldest first, whatever shares are sold.
    # Prices are made up to give the results of each ruling.

    def test_v0571_21(self):
        self.check([('2020-07-04', 6000, 10), ('2020-07-06', 5000, 10),
                    ('2020-08-10', 3000, 10), ('2020-08-11', 7000, 10)],
                   [('2020-07-05', 2000, 9.6), ('2020-07-08', 3000, 10 - 1/6),
                    ('2020-07-09', 3000, 10 - 7/30), ('2020-08-11', 2000, 10),
                    ('2020-12-25', 3000, 10 - 1/15)],
                   blocked={'2020-07-05': 800, '2020-07-08': 500,
                            '2020-07-09': 700},
                   released={'2020-12-25': 966.66}) # 966.67, but for a rounding

    def test_v1760_23(self):
        # The last sale is not in the ruling, which says what it would release.
        self.check([('2022-05-04', 6000, 10), ('2022-05-06', 5000, 10),
                    ('2022-06-10', 3000, 10), ('2022-06-20', 3000, 10)],
                   [('2022-05-05', 2000, 9.6), ('2022-05-09', 3000, 10 - 1/6),
                    ('2022-05-10', 3000, 10 - 7/30),
                    ('2022-06-17', 3000, 10 - 1/15),
                    ('2022-07-19', 2000, 9.875), ('2022-07-20', 3000, 10 - 1/15),
                    ('2022-07-21', 990, 10 - 5/99), ('2023-12-01', 10, 10)],
                   blocked={'2022-05-05': 800, '2022-05-09': 500,
                            '2022-05-10': 700, '2022-06-17': 200},
                   released={'2022-07-19': 800, '2022-07-20': 500,
                             '2022-07-21': 231, '2023-12-01': 669})

    def test_v0046_20(self):
        # The shares sold in November are not the ones bought back in March.
        self.check([('2018-06-01', 2500, 10), ('2019-03-08', 500, 10),
                    ('2019-03-20', 500, 10)],
                   [('2019-03-19', 500, 10 - 3.8666), ('2019-11-18', 1500, 16),
                    ('2019-11-19', 500, 19)],
                   blocked={'2019-03-19': 1933.30},
                   released={'2019-11-18': 1933.30})

    def test_v1294_22(self):
        # The loss of 2021 is also blocked for the 10,000 shares bought before.
        self.check([('2015-01-01', 18000, 10), ('2020-12-18', 5000, 9),
                    ('2021-10-28', 10000, 8)],
                   [('2020-12-31', 5000, 7), ('2021-12-21', 18000, 6)],
                   blocked={'2020-12-31': 15000, '2021-12-21': 35000},
                   released={'2021-12-21': 15000})

    def test_v3282_18(self):
        self.check([('2017-02-05', 4000, 10), ('2017-02-15', 4000, 10),
                    ('2017-03-15', 2000, 10), ('2017-03-20', 2000, 10),
                    ('2017-03-24', 2000, 10), ('2017-03-28', 2000, 10),
                    ('2017-04-01', 2000, 10)],
                   [('2017-02-08', 4000, 10.1), ('2017-02-20', 2000, 9.75),
                    ('2017-03-26', 2000, 9.7), ('2017-03-31', 2000, 10.2),
                    ('2017-04-05', 2000, 10.05)],
                   blocked={'2017-02-20': 500, '2017-03-26': 600})

    def test_row_without_shares(self):
        self.check([('2015-01-01', 10, 5), ('2015-01-01', 0, 5),
                    ('2015-07-01', 10, 3.5)],
                   [('2015-06-01', 10, 4), ('2015-12-15', 10, 5)],
                   blocked={'2015-06-01': 10}, released={'2015-12-15': 10})
        lots = trade([('2015-01-01', 10, 5)], [('2015-06-01', 10, 4)])
        lots.lots()[0].num_shares = 0
        wash.wash_all_lots(lots)
        self.assertEqual(lots.lots()[0].adjustment_code, '')

    def test_output_is_rejected_as_input(self):
        lots = trade([('2015-01-01', 10, 5), ('2015-07-01', 10, 3.5)],
                     [('2015-06-01', 10, 4)])
        wash.wash_all_lots(lots)
        with self.assertRaises(ValueError):
            wash.wash_all_lots(lots)

    # DGT V0279-25: all sold at a total gain, with losses in the oldest and the
    # newest purchases, and 20,000 of 25,000 shares bought back. Prices made up.

    def test_v0279_25_losses_are_blocked_first(self):
        self.check([('2018-05-17', 4060, 11), ('2020-06-05', 17940, 8),
                    ('2022-12-30', 3000, 11), ('2023-05-16', 10000, 9),
                    ('2023-07-03', 10000, 9)],
                   [('2023-05-04', 25000, 10), ('2023-12-03', 20000, 9)],
                   blocked={'2023-05-04': 7060}, released={'2023-12-03': 7060})

    # DGT V0913-08, 2nd phase, and V0515-16: a sale at a gain that is definitive.

    def test_definitive_gain_releases(self):
        self.check([('2015-01-01', 10, 5), ('2015-07-01', 10, 3.5)],
                   [('2015-06-01', 10, 4), ('2015-12-15', 10, 5)],
                   blocked={'2015-06-01': 10}, released={'2015-12-15': 10})

    # Window: DGT V2237-09, last paragraphs (art. 5.1 of the Civil Code).

    def check_window(self, sell_date, buy_date, is_blocked):
        self.check([('2010-01-01', 10, 5)] + (
                       [(buy_date, 10, 3)]), [(sell_date, 10, 4)],
                   blocked={sell_date: 10} if is_blocked else {})

    def test_window_ends_are_included(self):
        self.check_window('2012-01-10', '2011-11-09', False)
        self.check_window('2012-01-10', '2011-11-10', True)
        self.check_window('2012-01-10', '2012-03-10', True)
        self.check_window('2012-01-10', '2012-03-11', False)

    def test_window_counts_months_and_not_days(self):
        self.check_window('2024-04-17', '2024-06-17', True) # 61 days
        self.check_window('2024-04-17', '2024-06-18', False)

    def test_window_ends_with_a_shorter_month(self):
        self.check_window('2022-12-31', '2023-02-28', True)
        self.check_window('2022-12-31', '2023-03-01', False)

    # Examples of https://inlucro.org/normativa-anti-aplicacion-de-perdidas-en-el-irpf/
    # Not official. The article often gives only the month: days are made up.

    def test_inlucro_1(self):
        self.check([('2015-11-01', 10, 5), ('2016-12-01', 10, 3.5)],
                   [('2016-10-01', 10, 4)], blocked={'2016-10-01': 10})

    def test_inlucro_2(self):
        self.check([('2015-11-01', 10, 5), ('2016-10-01', 10, 3.5)],
                   [('2016-12-01', 10, 4)], blocked={'2016-12-01': 10})

    def test_inlucro_3(self):
        self.check([('2015-11-01', 10, 5), ('2016-10-01', 4, 3.5)],
                   [('2016-12-01', 10, 4)], blocked={'2016-12-01': 4})

    def test_inlucro_4(self):
        self.check([('2015-11-01', 10, 5), ('2015-12-01', 20, 4.5),
                    ('2016-01-01', 15, 4.8), ('2016-10-01', 4, 3.5),
                    ('2017-02-01', 7, 4.2)],
                   [('2016-12-01', 15, 4)], blocked={'2016-12-01': 8.5})

    def test_inlucro_5(self):
        self.check([('2015-11-01', 10, 5), ('2016-12-01', 10, 3.5),
                    ('2017-02-15', 10, 4.2)],
                   [('2016-10-01', 10, 4), ('2016-12-15', 10, 4)],
                   blocked={'2016-10-01': 10})

    def test_inlucro_6(self):
        self.check([('2015-11-01', 10, 5), ('2016-12-01', 10, 3.5),
                    ('2016-12-15', 10, 4.2)],
                   [('2016-10-01', 10, 4), ('2017-02-15', 10, 4)],
                   blocked={'2016-10-01': 10})

    def test_inlucro_7(self):
        self.check([('2015-11-01', 10, 5), ('2015-12-01', 10, 4),
                    ('2016-02-01', 20, 4.8)],
                   [('2016-01-15', 20, 4.7)], blocked={'2016-01-15': 3})

    def test_inlucro_8(self):
        self.check([('2015-11-01', 10, 4), ('2015-12-01', 10, 5),
                    ('2017-01-15', 10, 3)],
                   [('2016-12-15', 20, 3)], blocked={'2016-12-15': 20})

    def test_inlucro_9(self):
        self.check([('2015-11-01', 10, 4), ('2015-12-01', 10, 5),
                    ('2017-01-15', 10, 3)],
                   [('2016-12-15', 20, 4.2)], blocked={'2016-12-15': 8})

    def test_inlucro_10(self):
        # The author calls blocking the loss more prudent. V0279-25 does it.
        self.check([('2015-11-01', 10, 5), ('2015-12-01', 10, 4),
                    ('2017-01-15', 10, 3)],
                   [('2016-12-15', 20, 4.2)], blocked={'2016-12-15': 8})

    # Same article, part three. Its bonus shares are left out: they inherit the
    # date and cost of the old ones, so they are not a purchase (V0679-16). The
    # article rounds the first loss to 7,223.78.

    exercise = [('2015-08-12', 2573, 34593.70 / 2573), ('2016-03-22', 1800, 9.86),
                ('2016-03-22', 1800, 9.88), ('2016-04-01', 300, 9.61),
                ('2016-04-25', 1800, 9.81), ('2016-04-26', 350, 9.75),
                ('2016-04-28', 1800, 9.75)]

    def test_inlucro_exercise(self):
        self.check(self.exercise,
                   [('2016-04-22', 2100, 10.005), ('2016-04-28', 2150, 9.859)],
                   blocked={'2016-04-22': 7223.77, '2016-04-28': 1697.80})

    def test_inlucro_chapter_24(self):
        # The article ties each loss to the shares that replaced it, and so
        # releases 780.86. By shares (V0571-21), it is 700 of the 2,100.
        self.check(self.exercise,
                   [('2016-04-22', 2100, 10.005), ('2016-06-27', 2500, 7.7)],
                   blocked={'2016-04-22': 7223.77, '2016-06-27': 3892.54},
                   released={'2016-06-27': 2407.92})

    def test_inlucro_comment_of_2019_05_20(self):
        self.check([('2017-01-02', 2000, 1.1), ('2017-01-15', 1300, 0.85),
                    ('2017-01-31', 2700, 0.82), ('2017-02-27', 8700, 0.85)],
                   [('2017-02-05', 2300, 1), ('2017-02-07', 2000, 0.8)],
                   blocked={'2017-02-05': 200, '2017-02-07': 70})


# run_integ_tests checks the whole output, with the files in the tests/ directory.


if __name__ == '__main__':
    unittest.main()
