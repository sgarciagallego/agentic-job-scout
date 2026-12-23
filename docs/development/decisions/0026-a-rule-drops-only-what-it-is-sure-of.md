<!-- Diátaxis: explanation -->
# 0026. A rule drops only what it is sure of, in every country

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

The gate promises that missing information is never a reason to drop an advert. In some countries it broke that promise:

- "Perth, WA" was dropped as abroad for someone in Australia, though the advert said "fully remote within Australia".
- An employer's advert for the US hid its advert for Ireland, when both had the same title. No file recorded the second.
- A plain "$" in a Canadian advert was read as US dollars by the gate, and as Canadian ones by the note.
- Pay in lakh, or as "40.000 € - 50.000 €", was not read. The note then said "No pay data found".

[Decision 0020](0020-defaults-that-suit-every-software-job.md) keeps pay yearly, so that a day rate is only shown as advertised. But the board did not show it.

There is no complete, short list of the world's towns. Natural Earth's leaves out many, and rolecrawl ships a few for each country.

## 🎯 Decision

We will hold every rule to one test: it drops an advert only when it is sure. Anything less goes to the review with a doubt, or into the note in words.

- **Places.** A state of your own country, or its code where an address has one, is in your country. A town on no list passes with a doubt when the advert plainly says it is remote. Without that wording it is still dropped, and the run note names the place.
- **Two adverts for one role.** Only an advert that passes can stand in for another, and the other is recorded.
- **Living in another country.** "You must be based in Germany" is a doubt for someone elsewhere in the region. The wording can be about other applicants, or a time zone.
- **Pay.** One module, `figures.py`, reads pay for both the floor and the note. A figure in the text counts only when words beside it say it is pay. A plain "$" is your own dollar only when the role is surely in your country.
- **Rates.** This changes decision 0020: a rate can now be under the floor. A day, hour or month rate in the pay field is under `salary_floor` when a full year of it is. A full year is 260 days, 2,080 hours or 14 months, so it errs towards keeping the advert. The note's yearly figure takes 12 months, and gives none for a day or an hour.
- **Contracts and titles.** This changes decision 0020 too: someone who takes contract work also sees roles called only fixed-term. The words of a job title are found in any order.

We rejected:

- **A long list of towns.** It would never be complete, and a missing town would still be dropped.
- **Passing every unknown town.** Most adverts with only a town are office jobs there, and each would cost a review.
- **Working out a yearly figure from a day rate.** Nobody says how many days they will work.
- **Dropping "Hyderabad, Pakistan" for someone who commutes to Hyderabad in India.** People also commute across borders, so the review decides.
- **Reading a "$" by any country the advert names.** It helps only people paid in another currency, and a wrong guess drops adverts.

With your own `locations_ok`, the places that pass and drop stay as they were. This adds no setting. The [terminal output](../checklists/terminal-output.md) and [documentation](../checklists/documentation.md) checklists apply, and [vault writes](../checklists/vault-writes.md) for the board's Pay column.

## 📈 Consequences

- More adverts reach the review, within `max_reviews_per_run`. Titles in another order add some for everyone.
- Some adverts that passed are now dropped: pay that was not read before can be under the floor. So can a "$" that is your own.
- A board made earlier shows day rates after `./rolecrawl init` updates its Pay column.
- A suburb or a town's other name that no list holds must be added to `commutable`. The run note shows up to ten such places.
