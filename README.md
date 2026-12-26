# wash-sale-tracker

Software that calculates wash sale adjustments for ES taxes.

Note that the author is not a CPA or tax expert. This program most certainly contains bugs.

This script is inspired by [adlr/wash-sale-calculator](https://github.com/adlr/wash-sale-calculator), but rewritten so that the author could reason about how the replacement lots were being chosen. It also includes keeps track of some additional fields, like the original basis and buy date, to make it easy to correlate the output with a 1099-B.

## Dependencies

The script runs best in interactive mode if these two dependencies are installed:

* [terminaltables](https://github.com/Robpol86/terminaltables)
* [colorclass](https://github.com/Robpol86/colorclass)

# Running

To use the program from a terminal, run:

`python3 wash.py -w dummy_example.csv -o out.csv`

The csv file must have one buy or buy-sell trade per row. Each row must have all of the following columns, but the optional ones can remain blank:

| Column Header | Type | Description |
|---------------|------|-------------|
| Num Shares | Integer | The number of shares in this lot. |
| Symbol | String | Stock symbol. This is unused by the script, as all lots fed into the script are considered substantially identical. |
| Description | String | An arbitrary description of this lot. |
| Buy Date | Date (mm/dd/yyyy) | The date that this lot was actually bought. |
| Adjusted Buy Date | Date (mmdd/yyyy) | Optional. Not used by the Spanish rules. |
| Basis | Integer | The number of cents for the cost basis of this lot. |
| Adjusted Basis | Integer | Optional. Not used by the Spanish rules: losses are not added to the basis. |
| Sell Date | Date (mm/dd/yyyy) | Optional. The date that this lot was sold. |
| Proceeds | Integer | Optional. The number of cents that this lot was sold for. |
| Adjustment Code | String | Optional. Will be W if the lot is adjusted for a wash sale. |
| Adjustment | Integer | Optional. The number of cents of this lot's own loss that is blocked. |
| Form Position | String | Optional. This field is used as a tertiary sorting value, but is primarily used to associate lots before and after the script is run. |
| Buy Lot | String | Optional. Generally can be left blank. If two lots were acquired as part of the same buy order, put the same value here. This may occur if you bought a lot of stock, then sold off the lot in pieces (each piece would get a new line on the 1099b); if the broker automatically divided your buy order into pieces to execute; or if other factors caused the broker to split one buy lot into multiple lines on the 1099b. (This field is used to tell if there was a single purchase, see V0913-08 below). |
| Replacement For | String | Optional. The buy lots whose losses are in Washes, separated by a \| character. Populated by the script. |
| Is Replacement | Boolean (the strings true/false) | Optional. True if the lot was used as a replacement lot. |
| Loss Processed | Boolean (the strings true/false) | True if the lot was sold at a loss, or releases one. Populated by the script. |
| Washes | String | The blocked losses that this sale releases or, if unsold, that are still blocked, as `year:cents` separated by a \| character. Populated by the script. |

## Notes

The rules are those of article 33.5.f of the Spanish income tax law (LIRPF), as read by the tax authority (DGT) in these binding rulings:

| Ruling | Copy | What it settles |
|--------|------|-----------------|
| [V0913-08](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0913-08) | [text](doc/dgt/V0913-08.txt) | The whole procedure, with examples: which purchases count as a repurchase, and which shares keep or release their loss. |
| [V2237-09](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V2237-09) | [text](doc/dgt/V2237-09.txt) | The two months are counted from date to date. |
| [V0248-18](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0248-18) | [text](doc/dgt/V0248-18.txt) | A chain of repurchases keeps the loss blocked, even with sales at a gain in between. |
| [V0515-16](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0515-16) | [text](doc/dgt/V0515-16.txt) | Same, for a sale at a gain. Its one year for US markets is superseded by V0778-25. |
| [V0778-25](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0778-25) | [text](doc/dgt/V0778-25.txt) | NYSE and Nasdaq have two months, as EU markets do. |
| [V0571-21](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0571-21) | [text](doc/dgt/V0571-21.txt) | A definitive sale releases the oldest blocked losses, share by share. |
| [V1760-23](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V1760-23) | [text](doc/dgt/V1760-23.txt) | Same. Selling everything for good releases all that is left. |
| [V0046-20](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0046-20) | [text](doc/dgt/V0046-20.txt) | Same, even if the shares sold are not the ones that were bought back. |
| [V1294-22](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V1294-22) | [text](doc/dgt/V1294-22.txt) | Same, in a sale that is only definitive in part. |
| [V3282-18](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V3282-18) | [text](doc/dgt/V3282-18.txt) | What is left of the purchase being sold is the last to count as a repurchase. |
| [V0279-25](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0279-25) | [text](doc/dgt/V0279-25.txt) | The shares sold at a loss are blocked first, even if the sale as a whole made a gain. |

V0279-25 is the only ruling with a partial repurchase after selling some shares at a gain and others at a loss. It blocks the losses of both the oldest and the newest shares, though only "en principio": everything was sold for good in the same year, so the year ends the same either way.

The examples of [this inlucro.org article](https://inlucro.org/normativa-anti-aplicacion-de-perdidas-en-el-irpf/) (in Spanish, not official) are in `wash_test.py` too. It ties each blocked loss to the shares that replaced it, so its releases may differ from the ones here.

In short, for all the shares sold in one day:

* Purchases in the two months before count only up to the shares still held after the sale. Purchases in the two months after always count. Each purchase counts once, and a sale at a gain uses it up too if there are blocked losses.
* If only some shares were repurchased, those are the ones sold at a loss first, and among them the newest. The rest are a definitive sale.
* A definitive sale counts its own loss, and each of its shares releases the loss of one blocked share, oldest first. If it leaves no shares, it releases them all.
* A row with code W had its own loss blocked. In a row that has a Sell Date, Washes has the losses released by that sale (`year:cents`). They are never added to the basis: a gain is taxed in full.
* What is still blocked at the end is in Washes of the oldest unsold row, although it belongs to no row in particular.

Limits:

* The file must have all the trades since the first purchase, already matched first in, first out. The output of a previous run is rejected.
* Sales have no time, so what is bought and sold on the day of a sale does not count as a repurchase.
* The window is always two months. Whether it applies is up to who runs the script: shares of markets that are not regulated in the EU, nor equivalent, have one year (article 33.5.g).
* Bonus shares are not a purchase: they must inherit the date and cost of the old ones before running the script ([V0679-16](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V0679-16), as cited by the article above).

## Contributing

If you commit changes to this software, make sure all tests are passing. Check any change to the rules against the rulings in `doc/dgt`: `wash_test.py` has their examples. The ones in `tests/` come from the original US project, with the results expected in Spain. To verify that all the tests pass:

```
python3 lots_test.py
python3 wash_test.py
python3 run_integ_tests.py
```

