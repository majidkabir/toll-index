# Toll adjustment clause (English)

Template. Not legal advice: have it checked by a lawyer for your contract and its law.
Fill in the parts in [brackets].

---

**Toll adjustment**

1. The agreed freight rates contain a toll component of EUR [amount] per [trip / 100 kg / pallet]
   (the "base toll component"). It is linked to the Sootcase toll index, basket v1, lane
   [lane id, or BASKET], truck [truck id], series [index_total / index_excl_co2 / index_base_fx]
   (the "Index"), with the base value [value] of [month] (the "base value").
2. From the first day of each [month / quarter], the toll component is the base toll component ×
   the Index value of [the month before / the first month of that quarter] ÷ the base value,
   rounded to the cent. It is adjusted up and down alike. The rest of the freight rate is not
   changed by this clause.
3. An Index value is the newest value published for that month at sootcase.org/toll-index or in the
   GitHub releases of majidkabir/toll-index on or after its `final_from` date.
4. If no value is published for a month by the 20th day of the month after it, the last value
   published applies until one is.
5. If the Index is no longer published for three months in a row, either party may ask for the toll
   component to be set from the change in the legal toll rates on the lane, priced on the lane's
   published usages (`usages/v1`), or the parties agree a replacement in good faith.
6. Taxes and charges on fuel (including national CO2 taxes and the EU ETS2) are not covered by this
   clause.
