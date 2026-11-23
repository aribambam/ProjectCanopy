# Faux cards for testing Scan IC

Made by `notebooks/uat_ic_cards.py`. **These are not identity documents.** They can't pass for one:
- **Nothing from the real card:** no crest, no official title, no chip, no hologram, not the real card's colours.
- **Labelled:** "SPECIMEN · NOT AN IDENTITY DOCUMENT" and "MADE-UP DETAILS" are printed on each.
- **Unissued IC numbers:** every number uses place-of-birth code 00, which is never issued, so none is anyone's.
- **Text layout only:** the number is top left and the name and address bottom left, as on a MyKad, because that is
  what the scanner reads.
- **Made-up names, real villages:** the villages are real places (GeoNames).

## How to test

1. **Open the form.** Run the dashboard on the Mac and go to Portfolio → **+ New applicant**.
2. **Scan a card.** Choose **Scan IC** and pick one of the photos below.
3. **Check the result.** Compare what the page fills in and says with the table. Every field stays editable.

**To test a real phone photo:**
1. Print `print-sheet-A4.pdf` at 100% (the cards come out at real card size, 85.6 × 54 mm).
2. Photograph a card with a phone and send the photo to the Mac (AirDrop).
3. Scan it on the form as above.

Tilt, shadow and a lamp's glare are all worth trying.

| Photo | What it is | What the page should do |
|---|---|---|
| `01-clear.jpg` | Flat, straight-on | Rosli bin Hamid, 47, No 12 Kg Paya Sena, 06000 Jitra, Kedah; "Read from the IC ending 5671" |
| `02-two-line-name.jpg` | Name on two lines, tilted on a table | Nur Aisyah binti Mohd Firdaus, 41, Lot 88 Taman Seri Jitra, 06000 Jitra, Kedah |
| `03-chinese-name.jpg` | Chinese name, perspective and glare | Tan Kok Seng, 58, No 3 Jalan Besar, 06100 Kodiang, Kedah |
| `04-under-18.jpg` | Born 2010 | Siti Hajar binti Ismail, 16, with the warning "under 18"; adding her is then refused |
| `05-outside-the-plain.jpg` | Kuala Lumpur address | Kamal bin Jusoh, 54, No 21 Jalan Ampang, 50450 Kuala Lumpur, Wilayah Persekutuan |
| `06-on-a-table-glare-blur.jpg` | Tilted, perspective, glare and blur | As 01 |
| `07-sideways.jpg` | Turned a quarter | As 01 |
| `08-upside-down.jpg` | Upside down | As 01 |
| `09-not-a-card.jpg` | A shopping list | Refused: "No IC number found on the photo…"; nothing is filled in |

All nine gave these results on 23 Nov 2026 (the script prints what it read).

The scan fills in the name, age and address. Where they farm (village or GPS pin) is picked by the officer: the address
on the IC is where they live. The photo and the IC number are not kept; the page shows only the number's last four digits.
