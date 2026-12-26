"""Losses blocked by repurchases, under the Spanish income tax (IRPF).

The rules are those of art. 33.5.f of the LIRPF, as read by the Spanish tax
authority (DGT) in these binding rulings, copied in doc/dgt:

    V0913-08  The main one: the whole procedure, with worked examples.
    V2237-09  Same procedure. Counts the two months from date to date.
    V0248-18  Chains of repurchases, with sales at a gain in between.
    V0515-16  A sale at a gain can keep a loss blocked too. (Its one year for
              US markets is superseded by V0778-25.)
    V0778-25  NYSE and Nasdaq: two months, as in the EU. Markets that are not
              regulated or equivalent have one year (art. 33.5.g), which is not
              supported here.
    V0571-21  A blocked loss does not belong to the shares that replaced it. A
    V1760-23  definitive sale of any shares releases the oldest losses, share by
    V0046-20  share. Selling everything for good releases them all (V1760-23).
    V1294-22  Same, in a sale that is only definitive in part.
    V3282-18  Of the purchases before the sale, the rest of the one being sold is
              the last to count.
    V0279-25  A repurchase blocks the shares sold at a loss first, even if the
              sale as a whole made a gain.

Check any change against them. wash_test.py has their examples.
"""

import argparse
import calendar
import copy
import datetime
from functools import cmp_to_key
import lots as lots_lib
import logger as logger_lib

def _add_months(date, months):
    """Same day of another month, or that month's last day if it is shorter.

    This is how Spanish law counts periods set in months (art. 5.1 of the
    Civil Code, applied by V2237-09).
    """
    year, month = divmod(date.year * 12 + date.month - 1 + months, 12)
    month += 1
    day = min(date.day, calendar.monthrange(year, month)[1])
    return date.replace(year=year, month=month, day=day)

def _split_lot(num_shares, lot, lots):
    """Splits a lot in two, without losing or creating a cent.

    Args:
        num_shares: An integer, the number of shares that lot will keep.
        lot: A Lot object to split.
        lots: A Lots object, where the new lot is added next to lot.
    Returns:
        A Lot object with the rest of the shares.
    """
    portion = num_shares / lot.num_shares
    new_lot = copy.deepcopy(lot)

    for field in ('basis', 'adjusted_basis', 'proceeds', 'adjustment'):
        total = getattr(lot, field)
        kept = int(round(total * portion))
        setattr(lot, field, kept)
        setattr(new_lot, field, total - kept)

    new_lot.num_shares -= num_shares
    lot.num_shares = num_shares
    lots.add(new_lot, after=lot)
    return new_lot

def repurchased_lots(sell_date, lots):
    """Finds the purchases that count as a repurchase of what was sold.

    Args:
        sell_date: A datetime.date, the day of the sale.
        lots: A Lots object, the full set of lots.
    Returns:
        A list of Lot objects, oldest first, except that what is left of the
        purchases being sold goes last (V3282-18, V1760-23).
    """
    # Both ends included, from date to date (V2237-09).
    window_start = _add_months(sell_date, -2)
    window_end = _add_months(sell_date, 2)

    # Exception of V0913-08 (1st phase, A): earlier purchases do not count if
    # there was only one and no shares were held when the two months started.
    earlier_purchases = {lot.buy_lot for lot in lots
                         if window_start <= lot.buy_date <= sell_date}
    held_at_start = any(
        lot.buy_date < window_start and
        (lot.sell_date is None or lot.sell_date >= window_start)
        for lot in lots)
    if len(earlier_purchases) == 1 and not held_at_start:
        window_start = sell_date + datetime.timedelta(days=1)

    lots.sort(key=cmp_to_key(lots_lib.Lot.cmp_by_original_buy_date))
    being_sold = {lot.buy_lot for lot in lots if lot.sell_date == sell_date}
    return sorted([
        lot for lot in lots
        if lot.num_shares and window_start <= lot.buy_date <= window_end
        # A purchase cannot block two losses (V0913-08, 1st phase, end).
        and not lot.is_replacement
        # Earlier purchases only count up to the shares still held after the
        # sale (V0913-08, 1st phase, A, cases 1 to 3). As the oldest shares are
        # sold first, those are the ones not sold by the end of that day.
        # shortcut: sales have no time, so what is bought and sold on the day of
        # the sale never counts; add the time if intraday trades matter.
        and (lot.sell_date is None or lot.sell_date > sell_date)],
        key=lambda lot: lot.buy_lot in being_sold)

def _release_losses(num_shares, lot, pending):
    """Takes the oldest blocked losses out of pending, and gives them to a lot.

    They travel in washes, apart from the basis: a sale at a gain is taxed in
    full, and releases them too if it is definitive, "con independencia de que
    determinen ganancias o pérdidas" (V0913-08, 2nd phase; V2237-09; V0515-16;
    V0248-18). US rules add them to the basis instead.

    Args:
        num_shares: An integer, how many shares release the loss of as many, or
            None to release everything.
        lot: The Lot object that gets the losses.
        pending: A list of [number of shares, year, loss, buy lot], oldest first.
    """
    while pending and num_shares != 0:
        shares, year, loss, buy_lot = pending[0]
        taken = shares if num_shares is None else min(shares, num_shares)
        released = int(round(loss * taken / shares))
        lot.washes.append((year, released))
        lot.replacement_for.append(buy_lot)
        if taken == shares:
            pending.pop(0)
        else:
            pending[0] = [shares - taken, year, loss - released, buy_lot]
        if num_shares is not None:
            num_shares -= taken

def wash_one_sale(sell_date, lots, pending, logger=logger_lib.NullLogger()):
    """Blocks the losses of the shares sold one day that were repurchased.

    All the sales of a day are taken as one. If only some of the shares were
    repurchased, those are the ones sold at a loss first (V0279-25), and among
    them the newest (V0913-08, section 2). The rest are a definitive sale: their
    own loss counts, and each share releases the loss of one blocked share,
    oldest first (V0571-21, V1760-23, V0046-20).

    Args:
        sell_date: A datetime.date.
        lots: A Lots object, the full set of lots. Lots are split in place.
        pending: The blocked losses, as in _release_losses. Changed in place.
        logger: A logger_lib.Logger.
    """
    lots.sort(key=cmp_to_key(lots_lib.Lot.cmp_by_original_buy_date))
    # A row may have 0 shares, if a fraction of a share was rounded down.
    sold = [lot for lot in lots
            if lot.sell_date == sell_date and lot.num_shares]
    if not sold or not (pending or any(lot.is_loss() for lot in sold)):
        return

    replacements = repurchased_lots(sell_date, lots)
    num_sold = sum(lot.num_shares for lot in sold)
    num_definitive = max(
        num_sold - sum(lot.num_shares for lot in replacements), 0)
    logger.print_lots(
        'Sale of {}: {} shares, {} of them definitive'.format(
            sell_date, num_sold, num_definitive),
        lots, loss_lots=sold, replacement_lots=replacements)

    all_definitive = num_definitive == num_sold
    sold.sort(key=lots_lib.Lot.is_loss)
    for lot in sold:
        blocked = lot
        if num_definitive:
            blocked = None
            if lot.num_shares > num_definitive:
                blocked = _split_lot(num_definitive, lot, lots)
            num_definitive -= lot.num_shares
            _release_losses(lot.num_shares, lot, pending)
        while blocked:
            replacement = replacements.pop(0)
            rest = None
            if blocked.num_shares > replacement.num_shares:
                rest = _split_lot(replacement.num_shares, blocked, lots)
            elif replacement.num_shares > blocked.num_shares:
                replacements.insert(
                    0, _split_lot(blocked.num_shares, replacement, lots))
            replacement.is_replacement = True
            if blocked.is_loss():
                loss = blocked.proceeds - blocked.basis
                blocked.adjustment_code = 'W'
                blocked.adjustment = -loss
                pending.append(
                    [blocked.num_shares, sell_date.year, loss, blocked.buy_lot])
            blocked = rest

    # A definitive sale of everything releases what is left (V1760-23).
    held = any(lot.num_shares and lot.buy_date <= sell_date and
               (lot.sell_date is None or lot.sell_date > sell_date)
               for lot in lots)
    if all_definitive and not held:
        _release_losses(None, sold[-1], pending)

    for lot in lots:
        if lot.sell_date == sell_date:
            lot.loss_processed = lot.is_loss() or bool(lot.washes)

    logger.print_lots('Losses moved', lots)

def wash_all_lots(lots, logger=logger_lib.NullLogger()):
    """Blocks and releases the losses of all the sales, in chronological order.

    The losses still blocked at the end are left in the oldest unsold
    lot, although they do not belong to any.

    Args:
        lots: A Lots object, with all the trades since the first purchase.
        logger: A logger_lib.Logger.
    """
    if any(lot.loss_processed or lot.washes for lot in lots):
        raise ValueError('These lots are the output of a previous run. '
                         'Use the original trades instead.')

    pending = []
    for sell_date in sorted({lot.sell_date for lot in lots if lot.sell_date}):
        wash_one_sale(sell_date, lots, pending, logger)

    if pending:
        lots.sort(key=cmp_to_key(lots_lib.Lot.cmp_by_original_buy_date))
        _release_losses(
            None, next(lot for lot in lots if lot.sell_date is None), pending)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('-o', '--out_file')
    parser.add_argument('-w', '--do_wash', metavar='in_file')
    parser.add_argument('-q', '--quiet', action="store_true")
    parsed = parser.parse_args()

    if parsed.quiet:
        logger = logger_lib.NullLogger()
    else:
        logger = logger_lib.TermLogger()
    if parsed.do_wash:
        lots = lots_lib.Lots([])
        with open(parsed.do_wash) as f:
            lots = lots_lib.Lots.create_from_csv_data(f)
        logger.print_lots('Start lots', lots)
        wash_all_lots(lots, logger)
        if parsed.out_file:
            with open(parsed.out_file, 'w') as f:
                lots.write_csv_data(f)
        else:
            logger.print_lots('Final lots', lots)


if __name__ == "__main__":
    main()
