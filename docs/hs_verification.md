# HS lookup table: verification against WCO HS 2022

**Result: all 182 rows (86 distinct codes) in `data/hs_lookup.csv` match the official HS 2022 nomenclature. No code had to change.** Every row is now `verified = yes`.

- Checked on: 2026-12-16
- Source: World Customs Organization, *HS Nomenclature 2022 edition*, the official PDFs for [Chapter 61](https://www.wcoomd.org/-/media/wco/public/global/pdf/topics/nomenclature/instruments-and-tools/hs-nomenclature-2022/2022/1161_2022e.pdf) and [Chapter 62](https://www.wcoomd.org/-/media/wco/public/global/pdf/topics/nomenclature/instruments-and-tools/hs-nomenclature-2022/2022/1162_2022e.pdf), linked from the [WCO HS 2022 page](https://www.wcoomd.org/en/topics/nomenclature/instrument-and-tools/hs-nomenclature-2022-edition/hs-nomenclature-2022-edition.aspx).
- Text extracted with `pdftotext -layout` and saved in `docs/sources/wco_hs2022_ch61.txt` and `docs/sources/wco_hs2022_ch62.txt`.
- Re-run anytime: `python scripts/verify_hs_table.py docs/sources/wco_hs2022_ch61.txt docs/sources/wco_hs2022_ch62.txt`

## What was checked

1. **Every code exists** in HS 2022 (for example, 6201.20/.30/.40/.90 are the new HS 2022 coat subheadings).
2. **The fibre matches the subheading text.** A cotton row must point to an "Of cotton" subheading, a synthetic row to "Of synthetic fibres" or "Of man-made fibres", and so on.
3. **No more specific subheading was missed.** A row only uses "Of other textile materials" when the heading has no subheading for that fibre. Examples: wool → 6101.90, because 61.01 has no wool subheading; artificial → 6103.39, because 6103.3 only splits out synthetic fibres.
4. **Heading and group match the garment and gender**, checked by hand. For example, men's jackets go to 6103.3x "Jackets and blazers" and women's dresses to 6104.4x "Dresses".
5. A negative control (a cotton T-shirt deliberately set to 6109.90) is caught by the script.

## Correction made

- **The gender rule is Note 9 in both chapters.** The docs said "Chapter 62 Note 8", but in HS 2022 Chapter 62 Note 8 is about scarves. Fixed in `docs/contracts.md` and `src/garment_hs/lookup.py`. The rule itself was already correct: garments that cannot be identified as men's or women's go to the women's headings.

## Legal notes the table cannot see (known limits)

These rules in the official Notes depend on details a photo or our attributes don't capture. They are left to *Needs review* and the human reviewer:

| Note | Rule | Effect on us |
|---|---|---|
| Ch. 61 Note 4 | 61.05/61.06 (knitted shirts/blouses) exclude garments with pockets below the waist, a ribbed waistband or other tightening at the bottom, or fewer than 10 stitches/cm. 61.05 excludes sleeveless garments. | A knitted "shirt" with a ribbed hem may really be 61.10 or 61.14. |
| Ch. 61 Note 5 | 61.09 (T-shirts) excludes garments with a drawstring, ribbed waistband or other tightening at the bottom. | Such tops may be 61.10 or 61.14. |
| Ch. 61 Note 3 / Ch. 62 Note 3 | Suits and ensembles (matching sets) have their own subheadings. | Out of scope: one garment per item. |
| Ch. 61 Note 6 / Ch. 62 Note 4 | Babies' garments (body height ≤ 86 cm) go to 61.11/62.09 first. | Out of scope: no `babies` gender. |
| Ch. 61/62 Note 9 | Left-over-right closure means men's, right-over-left means women's, unless the cut clearly shows otherwise. | The LLM can use this as visual evidence for `gender`. Worth adding to the Day 3 prompt. |
| Section XI Note 2 | A garment of mixed fibres is classified by the fibre that predominates by weight. | This is why `declared_material` is the *main fibre by weight*. |
