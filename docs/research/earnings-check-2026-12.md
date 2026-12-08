# Outside earnings: the accuracy check of December 2026

The research plan of 8 December 2026 (M5) set a gate before MPs' outside earnings totals could be shown: work out by
hand, from the raw register entries, the totals for 30 MPs (the five highest and a spread across parties), and every
total must match the site's code to the pound. This file holds those workings, entry by entry. The definition is in
`src/hansard/earnings.py` and docs/DECISIONS.md, 95.

**Result: 30 of 30 match to the pound.**

## How the check was done

- **The register.** Every sitting MP's entries were read from the UK Parliament Members API
  (`/api/Members/{id}/RegisteredInterests`) on 8 December 2026, one request at a time. The entry numbers below are
  the API's own (`id`), so each can be found again; payers' addresses are left out here.
- **The 12 months.** Read on 8 December 2026, so the 12 whole calendar months before December 2026:
  **1 December 2025 to 30 November 2026**.
- **By hand.** For each MP, every entry in category 1 ("Employment and earnings") was read from the API's raw text
  and classified by the rules below without the site's code; the sums were then done on a calculator, and only then
  compared with the code's figure (`Earnings.worked`). A sum of pence is rounded to the nearest pound only at the end.
- **The rules**, as the site applies them:
  - "Payment: £X … Received on: D": counted in full if D is in the 12 months, otherwise not.
  - "Payment expected: …": not received, so not counted.
  - "Remuneration: £X a month / a year / a quarter / a week": £X, X/12, X/3 or X×52/12 for each month it covers
    in the 12 months, from its "From" date (or, with none, the date it was registered) to its "Until" date (or the
    end of the 12 months); a month covered in part counts in proportion to its days.
  - Anything else (a payment in kind, a sum that is not at the start of the entry, an ongoing payment whose note says
    the sum was backdated, has changed or is for another number of months): **not read**, not counted, and named on
    the MP's page.
- **Party** is as the Members API gave it on the day.
- **What the check changed.** The first version of the code misread entries the check found: it ignored a role's
  end date, read dates that contradict each other, and counted sums whose notes say they were backdated, have
  changed, are for another number of months or have not started. Each rule was added to the code and the
  definition, and every MP already checked was worked again; the results below are the final ones.

The 30: the five highest totals (Rishi Sunak, Sir Geoffrey Cox, Nigel Farage, Sir Jeremy Hunt, Sir Oliver Dowden),
and MPs of Labour, Labour (Co-op), the Conservatives, the Liberal Democrats, Reform UK, the SNP, the Green Party,
Plaid Cymru, Sinn Féin, Restore Britain and independents, chosen to include every kind of entry: one-off payments,
ongoing payments by the month, year and quarter, with and without start and end dates, payments outside the 12
months, payments expected, entries not read, and MPs whose total is nothing.

## Summary

| # | MP | Party | By hand | Code | Match |
|---|----|-------|--------:|-----:|:-----:|
| 1 | Rishi Sunak | Conservative | £1,576,699 | £1,576,699 | Yes |
| 2 | Sir Geoffrey Cox | Conservative | £1,469,193 | £1,469,193 | Yes |
| 3 | Nigel Farage | Reform UK | £494,201 | £494,201 | Yes |
| 4 | Sir Jeremy Hunt | Conservative | £330,990 | £330,990 | Yes |
| 5 | Sir Oliver Dowden | Conservative | £222,750 | £222,750 | Yes |
| 6 | Angela Rayner | Labour | £184,150 | £184,150 | Yes |
| 7 | Dan Carden | Labour | £41,850 | £41,850 | Yes |
| 8 | Dr Zubir Ahmed | Labour | £13,890 | £13,890 | Yes |
| 9 | Rachel Reeves | Labour | £54,573 | £54,573 | Yes |
| 10 | Sarah Sackman | Labour | £0 | £0 | Yes |
| 11 | Karl Turner | Labour | £0 | £0 | Yes |
| 12 | Stella Creasy | Labour (Co-op) | £986 | £986 | Yes |
| 13 | George Freeman | Conservative | £131,000 | £131,000 | Yes |
| 14 | Sir Andrew Mitchell | Conservative | £124,788 | £124,788 | Yes |
| 15 | Mark Garnier | Conservative | £14,000 | £14,000 | Yes |
| 16 | Sir Geoffrey Clifton-Brown | Conservative | £24,042 | £24,042 | Yes |
| 17 | Helen Grant | Conservative | £0 | £0 | Yes |
| 18 | Layla Moran | Liberal Democrat | £0 | £0 | Yes |
| 19 | Vikki Slade | Liberal Democrat | £14,458 | £14,458 | Yes |
| 20 | Sarah Gibson | Liberal Democrat | £5,175 | £5,175 | Yes |
| 21 | John Milne | Liberal Democrat | £0 | £0 | Yes |
| 22 | Lee Anderson | Reform UK | £101,976 | £101,976 | Yes |
| 23 | Richard Tice | Reform UK | £77,741 | £77,741 | Yes |
| 24 | Ayoub Khan | Independent | £9,202 | £9,202 | Yes |
| 25 | Carla Lockhart | Independent | £2,500 | £2,500 | Yes |
| 26 | Lara Bird | Scottish National Party | £0 | £0 | Yes |
| 27 | Hannah Spencer | Green Party | £1,954 | £1,954 | Yes |
| 28 | Llinos Medi | Plaid Cymru | £0 | £0 | Yes |
| 29 | John Finucane | Sinn Féin | £56,064 | £56,064 | Yes |
| 30 | Rupert Lowe | Restore Britain | £63,765 | £63,765 | Yes |

## The workings

### 1. Rishi Sunak (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14056 | Hoover Institution fellow | Payment £13,984.52, received 24 Nov 2025 | No (before 1 Dec 2025) | 0 |
| 14451 | Hoover Institution fellow | Payment £27,400.66, received 16 Jan 2026 | Yes | 27,400.66 |
| 14661 | Hoover Institution fellow | Payment £8,496.24, received 11 Feb 2026 | Yes | 8,496.24 |
| 15878 | Hoover Institution fellow | Payment £26,209.27, received 22 Jun 2026 | Yes | 26,209.27 |
| 16811 | Hoover Institution fellow | Payment £25,740.46, received 12 Aug 2026 | Yes | 25,740.46 |
| 16964 | Hoover Institution fellow | Payment £34,998.34, received 10 Sep 2026 | Yes | 34,998.34 |
| 14055 | Speaking | Payment £128,536.66, received 26 Nov 2025 | No | 0 |
| 15302 | Speaking | Payment £94,246.22, received 20 May 2026 | Yes | 94,246.22 |
| 15877 | Speaking | Payment £95,993.20, received 23 Jun 2026 | Yes | 95,993.20 |
| 15876 | Speaking | Payment £95,883.80, received 18 Jun 2026 | Yes | 95,883.80 |
| 17157 | Speaking | Payment £106,972.66, received 2 Oct 2026 | Yes | 106,972.66 |
| 17158 | Speaking | Payment £197,595.46, received 2 Oct 2026 | Yes | 197,595.46 |
| 14453 | Senior Advisor (Goldman Sachs) | Remuneration £1,096,544.13 "a year", with the note that it "is for services provided for the first 6 months period of the contract (i.e. July - December 2025)" | Not read: the note says the sum is for another period | 0 |
| 14449 | Sunday Times columnist | Remuneration £28,500 a quarter, from 21 Oct 2025 until 12 Oct 2027 | All 12 months: 12 × 28,500/3 | 114,000.00 |
| 15450 | Senior Advisor (Microsoft) | Remuneration £741,735 a year, from 9 Oct 2025 until 9 Oct 2026 | Dec 2025 to Sep 2026 (10 months) and 9 of October's 31 days: 741,735/12 × (10 + 9/31) | 636,057.70 |
| 14273 | Senior Advisor (Anthropic) | Remuneration "3,547 shares … value £373,000 a year" | Not read: shares, not a sum of money at the start of the entry | 0 |
| 17373 | Speaking engagement | Payment £113,104.76, received 13 Oct 2026 | Yes | 113,104.76 |

Total: 1,576,698.77, so **£1,576,699**, with 2 entries not read. Code: £1,576,699, 2 not read. **Match.**

### 2. Sir Geoffrey Cox (Conservative)

| Entry | Payer (role "Legal services" unless said) | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4712 | Withers LLP (Consultant Global Counsel) | Remuneration £293,400 a year (plus VAT) paid quarterly, from 1 Nov 2023 | All 12 months: 12 × 293,400/12 | 293,400.00 |
| 14242 | Withers LLP | Payment £47,500, received 14 Dec 2025 | Yes | 47,500.00 |
| 14458 | Withers LLP | Payment £7,500, received 14 Jan 2026 | Yes | 7,500.00 |
| 14707 | Withers LLP | Payment £5,000, received 15 Feb 2026 | Yes | 5,000.00 |
| 15190 | Withers LLP | Payment £10,000, received 15 Apr 2026 | Yes | 10,000.00 |
| 15419 | Withers LLP | Payment £12,500, received 15 May 2026 | Yes | 12,500.00 |
| 16723 | Withers LLP | Payment £3,750, received 15 Jul 2026 | Yes | 3,750.00 |
| 14705 | The Khan Partnership | Payment £23,000, received 15 Feb 2026 | Yes | 23,000.00 |
| 11924 | Dentons Mauritius LLP | No payment listed | – | 0 |
| 14201 | Prime Minister's Office, Mauritius | Payment £11,050, received 1 Dec 2025 | Yes (the first day) | 11,050.00 |
| 14203 | Travers Thorp Alberga | Payment £27,500, received 1 Dec 2025 | Yes | 27,500.00 |
| 14704 | Travers Thorp Alberga | Payment £50,000, received 15 Feb 2026 | Yes | 50,000.00 |
| 14966 | Travers Thorp Alberga | Payment £20,000, received 16 Mar 2026 | Yes | 20,000.00 |
| 15106 | Travers Thorp Alberga | Payment £25,625, received 2 Apr 2026 | Yes | 25,625.00 |
| 15420 | Travers Thorp Alberga | Payment £12,500, received 15 May 2026 | Yes | 12,500.00 |
| 14244, 14457, 14967, 15191, 15418, 16211, 16582, 16824, 17051, 17332, 17645 | Defence and Home Affairs Division, PMO Mauritius | 11 payments of £11,050, received 14 Dec 2025, 14 Jan, 16 Mar, 15 Apr, 15 May, 15 Jun, 1 Jul, 31 Jul, 1 Sep, 1 Oct and 1 Nov 2026 | All yes: 11 × 11,050 | 121,550.00 |
| 14595 | Al Daar Al Mihnia | Payment £110,591.51, received 31 Jan 2026 | Yes | 110,591.51 |
| 14710 | ABH Holdings SA | Payment £33,000, received 15 Feb 2026 | Yes | 33,000.00 |
| 14965, 15189, 15417, 17053, 17334, 17646 | ABH Holdings SA | 6 payments of £60,000, received 16 Mar, 15 Apr, 15 May, 1 Sep, 1 Oct, 1 Nov 2026 | All yes: 6 × 60,000 | 360,000.00 |
| 15193 | Janes Solicitors | Payment £5,000, received 15 Apr 2026 | Yes | 5,000.00 |
| 16825 | Janes Solicitors | Payment £3,000, received 31 Jul 2026 | Yes | 3,000.00 |
| 17333 | Janes Solicitors | Payment £34,500, received 1 Oct 2026 | Yes | 34,500.00 |
| 16584 | Williams and Belliard | Payment £125,000, received 1 Jul 2026 | Yes | 125,000.00 |
| 17052 | Williams and Belliard | Payment £27,500, received 1 Sep 2026 | Yes | 27,500.00 |
| 16725 | Etude A. O. Jankee | Payment £55,000, received 15 Jul 2026 | Yes | 55,000.00 |
| 16827 | Gherson LLP | Payment £27,500, received 31 Jul 2026 | Yes | 27,500.00 |
| 17644 | Gherson LLP | Payment £17,226.72, received 1 Nov 2026 | Yes | 17,226.72 |

Total: 1,469,193.23, so **£1,469,193**. Code: £1,469,193. **Match.** (The Withers payments are listed under the same
role as the annual remuneration; the register lists both, so both are counted.)

### 3. Nigel Farage (Reform UK)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 12159, 12306, 12307, 13440, 13442 | Presenter (GB News) | Payments received 28 Feb, 31 Mar, 15 Apr, 31 Jul, 29 Aug 2025 | No | 0 |
| 14025 | Presenter (GB News) | Payment £45,480, received 28 Nov 2025 | No (before 1 Dec) | 0 |
| 14121 | Presenter (GB News) | Payment expected £37,246.80 | Expected, not counted | 0 |
| 14247 | Presenter (GB News) | Payment £37,246.80, received 19 Dec 2025 | Yes | 37,246.80 |
| 15022 | Presenter (GB News) | Payment £40,662, received 31 Mar 2026 | Yes | 40,662.00 |
| 15487 | Presenter (GB News) | Payment £18,402, received 15 Jun 2026 | Yes | 18,402.00 |
| 12152 | Cameo video recordings | Payment £17,173.76, received 26 Feb 2025 | No | 0 |
| 14764 | Cameo video recordings | Payment £42,548.76, received 20 Feb 2026 | Yes | 42,548.76 |
| 8912 | Writing articles (Telegraph) | Remuneration £4,000 a month approx., no "From"; registered 4 Aug 2024 | All 12 months: 12 × 4,000 | 48,000.00 |
| 11708 | Social media (X Corp) | Payment £1,296.41, received 27 Dec 2024 | No | 0 |
| 14263, 14261, 14260, 14414, 14413, 14582, 14583, 14767, 14766, 16950, 17353 | Social media (X Corp) | Payments £420.96 (24 Dec 2025), £74.73 and £1,367.55 (10 Dec 2025), £794.78 (7 Jan 2026), £504.14 (21 Jan), £893.69 (4 Feb), £432.18 (13 Feb), £67.70 (11 Mar), £456.69 (4 Mar), £289.51 (9 Sep), £50.75 (8 Oct 2026) | All yes | 5,352.68 |
| 11707, 12157, 12301 | Social media work (Google) | Payments received 27 Dec 2024, 25 Feb and 25 Mar 2025 | No | 0 |
| 14262, 16948, 16947, 14765 | Social media work (Google) | Payments £128.67 (24 Dec 2025), £1,161.58 (25 Aug 2026), £129.36 (23 Jul 2026), £116.20 (25 Feb 2026) | All yes | 1,535.81 |
| 11774 | Brand Ambassador (Direct Bullion) | Payment £91,200, received 6 Jan 2025 | No | 0 |
| 15494 | Brand Ambassador (Direct Bullion) | Payment £270,000, received 29 May 2026 | Yes | 270,000.00 |
| 12161 | Commentator (News PTY) | Payment £25,368, received 24 Feb 2025 | No | 0 |
| 15275 | Commentator (News PTY) | Payment £14,052.64, received 20 May 2026 | Yes | 14,052.64 |
| 13450, 13451, 13452 | Speaking engagement (Imperial Independent Media) | Payments received 8 May, 19 May, 10 Jun 2025 | No | 0 |
| 14588 | Speaking engagement (The Club for Growth) | Payment expected £27,856.88 | Expected, not counted | 0 |
| 15021 | Speaking engagement (The Club for Growth) | Payment £16,400, received 19 Mar 2026 | Yes | 16,400.00 |

Total: 494,200.69, so **£494,201**, with 2 payments expected not counted. Code: £494,201. **Match.**

### 4. Sir Jeremy Hunt (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 13311 | Speaking engagement (Chartwell Partners) | Payment £30,000, received 8 Sep 2025 | No | 0 |
| 14569, 14570, 14689, 14924, 14926, 14925, 14927, 15164, 15241, 16068, 17033, 17012, 17010, 17011, 17114, 17115, 17152, 17215, 17216 | Speaking engagement (Chartwell Partners) | 19 payments: £16,000 and £12,000 (11 Feb 2026), £16,000 (5 Mar), £17,000 (18 Mar), £17,000 (26 Mar), £17,000 (20 Mar), £20,000 (27 Mar), £17,000 (1 May), £17,000 (13 May), £10,000 (26 Jun), £16,000 (2 Sep), £16,000 (16 Sep), £16,000 (15 Sep), £16,000 (16 Sep), £10,000 and £5,200 (29 Sep), £20,000 (6 Oct), £16,000 (8 Oct), £20,000 (6 Oct 2026) | All yes | 294,200.00 |
| 14644 | Advisory board (RL Datix) | Payment £35,000, received 16 Feb 2026, "paid … to Patient Safety Watch" | Yes (counted as registered) | 35,000.00 |
| 15243 | Speaking engagement in Japan | Payment expected £2,500 | Expected, not counted | 0 |
| 17147 | Speaking engagement (Edinburgh International Book Festival) | Payment £440, received 1 Oct 2026 | Yes | 440.00 |
| 17117 | Speaking engagement (Boodles) | "Payment: Purchase of 72 copies of my recently published book, value £1,440" | Not read: a payment in kind | 0 |
| 17149 | Speaking engagement (How To Academy) | Payment £1,000, received 11 Sep 2026 | Yes | 1,000.00 |
| 17220 | Speaking engagement (Perrin Services) | "Payment: The purchase of £2500 worth of my recently published book, value £2,500" | Not read: a payment in kind | 0 |
| 17218 | Speaking engagement (Multiverse UK) | Payment expected £10,000 | Expected, not counted | 0 |
| 17363 | Speaking engagement (Word Up North) | Payment £350, received 26 Oct 2026 | Yes | 350.00 |

Total: **£330,990**, with 2 entries not read and 2 payments expected. Code: £330,990, 2 not read. **Match.**

### 5. Sir Oliver Dowden (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14022 | Strategy Adviser (Caxton Associates) | Payment £15,000, received 17 Nov 2025 | No | 0 |
| 14724, 15363, 16982 | Strategy Adviser (Caxton Associates) | Payments of £15,000 received 9 Mar, 28 May, 1 Sep 2026 | All yes | 45,000.00 |
| 17374 | Strategy Adviser (Caxton Associates) | Payment £10,000, received 19 Oct 2026 | Yes | 10,000.00 |
| 14021 | Strategy Adviser (Heni) | Payment £10,000, received 17 Nov 2025 | No | 0 |
| 14198, 14390, 14545, 14797, 15116, 15278 | Strategy Adviser (Heni) | Payments of £10,000 received 15 Dec 2025, 12 Jan, 6 Feb, 13 Mar, 16 Apr, 8 May 2026 | All yes: 6 × 10,000 | 60,000.00 |
| 14316, 14796, 15964, 17102 | Strategy Adviser (Francisco Partners) | Payments £35,000 (2 Jan 2026), £12,500 (13 Mar), £20,000 (17 Jun), £11,250 (23 Sep 2026) | All yes | 78,750.00 |
| 15170 | Strategy Adviser (Francisco Partners) | "Payment: Return flights (£6,419.87), accommodation …, value £9,017.87" | Not read: travel, a payment in kind | 0 |
| 17232 | Mentor (Mentor Hub) | Payment £4,000, received 12 Oct 2026 | Yes | 4,000.00 |
| 17300, 17599 | Strategic Adviser (Man Capital) | Payments of £12,500 received 16 Oct and 6 Nov 2026 | Both yes | 25,000.00 |
| 17622 | Strategic Adviser (Man Capital) | "Payment: Return flights (£3685), accommodation …, value £8,008.33" | Not read: travel | 0 |

Total: **£222,750**, with 2 entries not read. Code: £222,750, 2 not read. **Match.**

### 6. Angela Rayner (Labour)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14734 | Speaking engagement (JLA Speakers) | Payment £19,000, received 13 Feb 2026 | Yes | 19,000.00 |
| 14779 | Speaking engagement (Chartwell Speakers) | Payment £10,000, received 10 Mar 2026 | Yes | 10,000.00 |
| 14940 | Speaking engagement (Chartwell Speakers) | Payment £20,000, received 25 Mar 2026 | Yes | 20,000.00 |
| 15824 | Speaking engagement (Chartwell Speakers) | Payment £20,000, received 22 Jun 2026 | Yes | 20,000.00 |
| 15823 | Speaking engagement (Chartwell Speakers) | Payment £21,250 (the note: hotel £1,000, dinner £250, fee £20,000), received 22 Jun 2026 | Yes, as registered | 21,250.00 |
| 14929 | Speaking engagement (Signum Global Advisors) | Payment £10,000, received 20 Mar 2026, paid directly to a charity | Yes, as registered | 10,000.00 |
| 15246 | Writing a book | Payment £76,500 (advance), received 13 May 2026 | Yes | 76,500.00 |
| 15501 | Speaking engagement (Mouradian Foundation) | Payment £5,000, received 18 Jun 2026, paid to a charity | Yes, as registered | 5,000.00 |
| 16625 | Media (Global Media Group) | Payment £2,400, received 24 Jul 2026 | Yes | 2,400.00 |

Total: **£184,150**. Code: £184,150. **Match.**

### 7. Dan Carden (Labour)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 12322 | Advisory Board, Steps Together Group | Remuneration £3,000 a month, from 1 Apr 2025 | All 12 months: 12 × 3,000 | 36,000.00 |
| 13339 | Advisor, Green Rock Robotics | "Remuneration: Share options of 0.1% (valued at £35,000 in total), value £1,458 a month" | Not read: share options | 0 |
| 14466 | Writing articles | Payment £850, received 29 Jan 2026, donated to a charity | Yes, as registered | 850.00 |
| 16323 | Speaking engagements | Payment expected £1,000 | Expected, not counted | 0 |
| 16561 | Speaking engagements | Payment £5,000, received 25 Jun 2026 | Yes | 5,000.00 |

Total: **£41,850**, with 1 entry not read and 1 payment expected. Code: £41,850, 1 not read. **Match.**

### 8. Dr Zubir Ahmed (Labour)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14814 | NHS surgeon (the role's entry: "Until: 1 October 2025") | Remuneration £2,065 a month, "From: 6 April 2026", no end date of its own | Not read: with its role's end date it ends before it starts, so the months it covers cannot be told | 0 |
| 14813 | NHS surgeon | Payment £13,890, received 26 Feb 2026 | Yes | 13,890.00 |

Total: **£13,890**, with 1 entry not read. Code: £13,890, 1 not read. **Match.** (The first version of the code read
14814 as running from 6 April 2026 to the end of the 12 months, £16,175.83 more, without looking at its role's end
date. The check found it, and George Freeman's below; the code now reads a role's dates and leaves conflicting dates
unread.)

### 9. Rachel Reeves (Labour)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4424 | Writing a book | No payment listed | – | 0 |
| 17546 | Speaking engagements (Chartwell Speakers) | "Payment: £173.26 Travel expenses for speaking engagement", received 21 Oct 2026 | Yes: a sum in pounds at the start, so counted as registered | 173.26 |
| 17545 | Speaking engagements | Payment £14,400, received 21 Oct 2026, donated to a community organisation | Yes, as registered | 14,400.00 |
| 17725 | Speaking engagements | "Payment: Travel expenses for a speaking engagement, value £153.28" | Not read: no sum at the start | 0 |
| 17726 | Speaking engagements | "Payment: Travel expenses for a speaking engagement, value £136.20" | Not read | 0 |
| 17727 | Speaking engagements | Payment £40,000 for two engagements, received 18 Nov 2026 | Yes | 40,000.00 |

Total: 54,573.26, so **£54,573**, with 2 entries not read. Code: £54,573, 2 not read. **Match.** (The two ways of
registering travel expenses are treated differently, as the rules say: see "For the owner to check" below.)

### 10. Sarah Sackman (Labour)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14080 | Self-employed barrister (London Borough of Camden) | Payment £2,562.50, received 10 Jan 2025 | No | 0 |
| 9613 | Self-employed barrister (Ricardo Gama) | No payment listed | – | 0 |

Total: **£0**. Code: £0. **Match.**

### 11. Karl Turner (Labour)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 15427 | Guest Panellist (Hat Trick Productions) | Payment expected £1,500 | Expected, not counted | 0 |

Total: **£0**, with 1 payment expected. Code: £0. **Match.**

### 12. Stella Creasy (Labour (Co-op))

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14445 | Writing articles (Guardian) | Payment £296.68, received 6 Mar 2025 | No | 0 |
| 14337 | Writing articles | Payment £150, received 27 Nov 2025 | No (before 1 Dec) | 0 |
| 14460 | Writing articles | Payment £347, received 29 Jan 2026, to her staffing budget | Yes, as registered | 347.00 |
| 15029 | Writing articles | Payment £323.08, received 16 Apr 2026 | Yes | 323.08 |
| 16443 | Writing articles | Payment £315.49, received 16 Jul 2026 | Yes | 315.49 |

Total: 985.57, so **£986**. Code: £986. **Match.**

### 13. George Freeman (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 7606 | Science and Technology Advisor, The Pioneer Group (role "Until: 31 May 2026") | Remuneration £5,000 a month, from 1 Aug 2024, no end date of its own | December 2025 to May 2026, ending with its role: 6 × 5,000 | 30,000.00 |
| 7604 | Chairman of Advisory Board, Nodenza Venture Partners | Remuneration £1,500 a month, from 1 Aug 2024 | All 12 months | 18,000.00 |
| 11257 | Advisor, Nighthawk Partners | Remuneration £3,000 a month, from 16 Oct 2024 until 31 Mar 2026 | December 2025 to March 2026: 4 × 3,000 | 12,000.00 |
| 11423 | Advisory Board, Space 4 Earth VC Fund | "Remuneration: £1,000 a month Payments have yet to start." | Not read: its note says it is not yet paid | 0 |
| 11843 | Advisor to the Board of Trustees, The Guy Foundation Family Trust | Remuneration £3,000 a month, from 14 Feb 2025 | All 12 months | 36,000.00 |
| 14217 | Speaker, Oxford Global CEO Programme | Payment £5,000, received 12 Dec 2025 | Yes | 5,000.00 |
| 16993 | Adviser, Firgun Ventures | Remuneration £5,000 a month, from 1 Jun 2026 | June to November: 6 × 5,000 | 30,000.00 |

Total: **£131,000**, with 1 entry not read. Code: £131,000, 1 not read. **Match.** (The first version of the code
gave £173,000: it counted 7606 for all 12 months, not stopping at its role's end on 31 May 2026, and counted 11423,
which its note says has not started. Both rules were added to the code and the definition, and every MP already
checked was worked again.)

### 14. Sir Andrew Mitchell (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4335 | Writing a book | No payment listed | – | 0 |
| 12690 | Senior Advisor to the CEO, Africa50 | Remuneration £22,000 a quarter, from 27 Jun 2025 | All 12 months: 12 × 22,000/3 | 88,000.00 |
| 14581 | Adviser, SuBaha Investments | Remuneration £44,304 a year, from 2 Feb 2026 | 27 of February's 28 days and March to November (9 months): 44,304/12 × (9 + 27/28) | 36,788.14 |

Total: 124,788.14, so **£124,788**. Code: £124,788. **Match.**

### 15. Mark Garnier (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4834 | Chair of the Advisory Board, Shetland Space Centre | Remuneration £2,500 a month, from 1 Oct 2020 until 31 Aug 2022 | No | 0 |
| 6350 | Shetland Space Centre | Payment £15,000, received 24 May 2024 | No | 0 |
| 4837 | Independent Non-executive Director, Super Sharp Space Systems | Remuneration £8,000 a year, from 1 Sep 2023, paid to Kemyel Ltd | All 12 months, as registered | 8,000.00 |
| 7907 | Super Sharp Space Systems | Remuneration £500 a quarter, from 18 Jul 2024 | All 12 months: 12 × 500/3 | 2,000.00 |
| 12540 | Super Sharp Space Systems | Payment £2,000, received 2 Jun 2025 | No | 0 |
| 14500 | Super Sharp Space Systems | Payment £2,000, received 3 Feb 2026 | Yes | 2,000.00 |
| 17119 | Super Sharp Space Systems | Payment £2,000, received 30 Sep 2026 | Yes | 2,000.00 |
| 13646 | Business referral, GBMW Ltd | Payment £10,620, received 23 Oct 2025 (its hours note adds "A balance of £1,393.44 was paid on 22 December 2025") | No; the balance is not registered as a payment of its own, so it is not counted | 0 |
| 13942 | Non executive director, Space Solar Group | "Remuneration: Growth shares relating to the business, number still to be determined …, value £0 a year" | Not read: shares | 0 |
| 17759 | Non executive director, Global Physical Commodities | No payment listed | – | 0 |

Total: **£14,000**, with 1 entry not read. Code: £14,000, 1 not read. **Match.**

### 16. Sir Geoffrey Clifton-Brown (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4708 | Partner, East Beckham partnership | "Remuneration: The use of a car belonging to the partnership …, value £14,000 a year" | Not read: a benefit in kind | 0 |
| 17269 | Partner, East Beckham partnership | Payment £24,041.76, received 1 Oct 2026 | Yes | 24,041.76 |

Total: 24,041.76, so **£24,042**, with 1 entry not read. Code: £24,042, 1 not read. **Match.**

### 17. Helen Grant (Conservative)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 15202 | Campaign Board Chair, Archeva | "Remuneration: £2,500 a quarter The initial payment has been backdated to 1 April 2026 …", from 8 May 2026 | Not read: the note says it was backdated, so the months it covers are not those given | 0 |
| 15223 | School Governor, Rugby School Nigeria | "Remuneration: £4,000 a month The initial payment has been backdated to 1 March 2026 …", from 4 Jun 2026 | Not read, likewise | 0 |

Total: **£0**, with 2 entries not read. Code: £0, 2 not read. **Match.**

### 18. Layla Moran (Liberal Democrat)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4924 | Non-executive Director, Semiconductor Catapult | "Remuneration: £18,621 a year paid quarterly, current remuneration level backdated to 1 July 2026", from 30 Jun 2023 | Not read: the rate before July 2026 is not given | 0 |

Total: **£0**, with 1 entry not read. Code: £0, 1 not read. **Match.**

### 19. Vikki Slade (Liberal Democrat)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 6130 | Councillor, BCP Council (role "From: 5 July 2024") | Remuneration £14,458 a year, no dates of its own | From its role's start, so all 12 months | 14,458.00 |

Total: **£14,458**. Code: £14,458. **Match.**

### 20. Sarah Gibson (Liberal Democrat)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 7355 | Councillor, Wiltshire Council | Remuneration £1,322.42 a month, until 25 Nov 2025 | No: ended before 1 Dec 2025 | 0 |
| 13871, 13870 | Councillor, Wiltshire Council | Payments received 25 Jan 2025 and 25 Dec 2024 | No | 0 |
| 13498, 13489, 13486, 13494, 13495, 13487, 13492, 13497, 13685, 13488, 13738, 13491, 13490, 13493 | Lecturer, University of Bath | 14 payments received between 25 Jul 2024 and 25 Sep 2025 | No | 0 |
| 14002 | Lecturer, University of Bath | Payment £418.78, received 25 Nov 2025 | No (before 1 Dec) | 0 |
| 14051 | Lecturer, University of Bath | Remuneration £431.28 a month, from 1 Dec 2025 | All 12 months: 12 × 431.28 | 5,175.36 |

Total: 5,175.36, so **£5,175**. Code: £5,175. **Match.**

### 21. John Milne (Liberal Democrat)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 6776 | West Sussex County Councillor | Remuneration £1,174.80 a month, until 8 Apr 2025 | No | 0 |

Total: **£0**. Code: £0. **Match.**

### 22. Lee Anderson (Reform UK)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4180 | Presenter/Contributor, GB News | Remuneration £100,000 a year paid monthly, from 1 Mar 2023 | All 12 months | 100,000.00 |
| 14054, 14053, 14128 | Social Media, X Corp | Payments received 13 Nov, 26 Nov, 13 Nov 2025 | No | 0 |
| 14209, 14323, 14324, 14398, 14729, 14728, 14916, 14915, 15068, 15069, 15162, 15163, 16753, 16754, 16924, 16925 | Social Media, X Corp | 16 payments: £143.65 (10 Dec 2025), £125.23 (24 Dec), £96.57 (7 Jan 2026), £137.92 (21 Jan), £219.50 (18 Feb), £109.84 and £109.84 (4 Mar), £72.78 (18 Mar), £38.38 (15 Apr), £78.28 (1 Apr), £126.24 (29 Apr), £38.38 (15 Apr), £189.69 (5 Aug), £184.62 (22 Jul), £211.51 (3 Sep), £93.81 (19 Aug 2026) | All yes | 1,976.24 |

Total: 101,976.24, so **£101,976**. Code: £101,976. **Match.** (Two payments of £109.84 on 4 March 2026 are
registered as two entries, so both are counted.)

### 23. Richard Tice (Reform UK)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 6657 | Non Executive Director, Quidnet REIT | Remuneration £10,270 a quarter ("variable depending on rent roll"), no dates; registered 24 Jul 2024 | All 12 months: 12 × 10,270/3 | 41,080.00 |
| 14498 | Quidnet REIT | Remuneration £9,005.94 a quarter (management fee), from 31 Dec 2025 | 1 of December's 31 days and January to November (11 months): 9,005.94/3 × (11 + 1/31) | 33,118.62 |
| 14497 | Social media activity on X | Payment £216.21, received 3 Feb 2026 | Yes | 216.21 |
| 14101 | Social media activity on X | Payment £325.85, received 9 Jan 2026 | Yes | 325.85 |
| 17697 | Speaking Engagement, Mouradian Foundation | Payment £3,000, received 19 Nov 2026 | Yes | 3,000.00 |
| 17766 | Speaking Engagement, The Newcore Foundation | Payment £2,000, received 3 Dec 2026 | No: after 30 Nov 2026 (it will count from next month's reading) | 0 |

Total: 77,740.68, so **£77,741**. Code: £77,741. **Match.**

### 24. Ayoub Khan (Independent)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 13707, 13698, 13694, 13696, 13700, 13703, 13695, 13697, 13699, 13705, 13701, 13702, 13708, 13709, 13704, 13706 | Councillor, Birmingham City Council | 16 payments received between 28 Feb 2024 and 28 Oct 2025 | No | 0 |
| 13994 | Councillor | Payment £1,662.73, received 28 Nov 2025 | No (before 1 Dec) | 0 |
| 14252, 14432, 14651, 14885, 15174 | Councillor | 5 payments of £1,662.73, received 26 Dec 2025, 28 Jan, 27 Feb, 27 Mar, 28 Apr 2026 | All yes: 5 × 1,662.73 | 8,313.65 |
| 15794 | Councillor | Payment £888.49, received 28 May 2026 | Yes | 888.49 |
| 6052 | Director and employee, barrister | No payment listed | – | 0 |

Total: 9,202.14, so **£9,202**. Code: £9,202. **Match.**

### 25. Carla Lockhart (Independent, as the Members API gave it)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4896 | Farming and administrative duties (family farm) | Remuneration £2,500 a year, no dates; registered 11 Jan 2020 | All 12 months | 2,500.00 |

Total: **£2,500**. Code: £2,500. **Match.**

### 26. Lara Bird (Scottish National Party)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 16312 | Senior Parliamentary Researcher, IPSA | Remuneration £4,556.33 a month, "Until: 19 June 2026", no start; registered 13 Jul 2026 | Not read: with no start date and registered after it ended, the months it covers cannot be told | 0 |

Total: **£0**, with 1 entry not read. Code: £0, 1 not read. **Match.**

### 27. Hannah Spencer (Green Party)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14785 | Local Councillor, Trafford Council | Remuneration £1,165.03 a month, until 7 May 2026, no start; registered 18 Mar 2026 | From its registration: 14 of March's 31 days, April, and 7 of May's 31 days: 1,165.03 × (1 + 21/31) | 1,954.24 |

Total: 1,954.24, so **£1,954**. Code: £1,954. **Match.** (Counting from the date of registration may leave out
months before it: see "For the owner to check".)

### 28. Llinos Medi (Plaid Cymru)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 14108 | Council Leader, Ynys Môn | Payment £1,530.67, received 25 Jul 2024 | No | 0 |

Total: **£0**. Code: £0. **Match.**

### 29. John Finucane (Sinn Féin)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 4743 | Director, Finucane Toner Ltd (Solicitors) | Remuneration £4,672 a month, from 1 Jan 2020 | All 12 months: 12 × 4,672 | 56,064.00 |

Total: **£56,064**. Code: £56,064. **Match.**

### 30. Rupert Lowe (Restore Britain)

| Entry | Role | Register | In the 12 months? | Counted |
|---|---|---|---|---:|
| 8453, 8454, 8448, 8449, 11863, 12031 | Director roles, farm owner, media appearance | No payment listed | – | 0 |
| 14292, 14579, 14671, 14937, 15017, 15130, 15229, 15311, 15422, 16359, 16585, 16704, 16790, 16942, 16980 | Social Media, X Corp | 15 payments: £1,850.25 (8 Jan 2026), £2,209.01 (18 Feb), £5,803.16 (4 Mar), £3,185.69 (1 Apr), £3,146.50 (15 Apr), £3,835.58 (29 Apr), £2,770.14 (14 May), £3,593.35 (28 May), £11,724.97 (10 Jun), £10,265.50 (7 Aug), £4,412.76 (22 Jul), £3,126.35 (5 Aug), £2,885.36 (19 Aug), £2,542.04 (3 Sep), £2,413.89 (16 Sep 2026) | All yes | 63,764.55 |

Total: 63,764.55, so **£63,765**. Code: £63,765. **Match.**

## For the owner to check before it goes live

- **Entries not read are not counted, only named** (21 entries for 16 MPs on 8 December 2026). Most are payments
  in kind or shares, for example Rishi Sunak's shares and Sir Geoffrey Clifton-Brown's car, and most say their
  value; the rest have notes or dates that do not say which months they cover. If payments in kind should count at
  their stated value, that is a change of definition.
- **Expenses registered with a sum at the start are counted** ("Payment: £173.26 Travel expenses …"), while those
  written "value £…" are not read (Rachel Reeves, 9 above). Both are as registered, but the two forms are treated
  differently.
- **An ongoing payment with no start date, for it or its role, is counted from the date it was registered** (Hannah Spencer, 27), which
  can leave out months before it was registered; one with an end date before its registration is not read (Lara
  Bird, 26).
- **Payments made to a charity, a member's company or office budget are counted**, as the register lists them under
  employment and earnings (Angela Rayner, Stella Creasy, Rishi Sunak). The page says so.
- **Notes are read only for a few warning words** (backdated, increased from, a number of months, not yet paid).
  A sum explained differently in a note is counted as its "a month" or "a year" says.
- **The 12 months move on the first of each month**, and the register is read weekly, so a total can change once
  a month with no new entry.

The code's own check of these workings: `tests/test_earnings.py` holds a few of these entries as they were read,
with the totals worked out here.
