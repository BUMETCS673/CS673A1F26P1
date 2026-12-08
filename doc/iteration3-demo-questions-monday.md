# Demo Questions: Monday, Dec 7 (Rehearsal)

**Boston Events Planner · BU MET CS673 · Iteration 3**

Use these on **Monday, Dec 7 only**. The chatbot works out phrases like "three days from now" from today's date, so on Tuesday use [the Tuesday list](iteration3-demo-questions-tuesday.md).

Each question is a small puzzle the rule-based parser cannot read, so the AI model (Gemini) solves it and the app returns one matching event.

## How to use

1. Sign in at http://localhost:3000.
2. Paste a question into **Your request** on the Events page and press **Send**.
3. **Thinking…** appears for about a second, then one event card.

## Questions

### 1. Gallery talk: printmaking in Boston

```text
If today is the start of finals week and I have exams every day except the day exactly three days from now, what's something artsy I could do that evening?
```

- **The model works out:** three days after Monday is Thursday, Dec 10, and "artsy" means Arts.
- **Expected card:** Gallery talk: printmaking in Boston · Thu, Dec 10, 6:00 PM · Fort Point

### 2. Ramen night for grad students

```text
My last exam is the day after tomorrow, and I want to celebrate that evening with a big bowl of noodles in Allston. Anything going on?
```

- **The model works out:** the day after tomorrow is Wednesday, Dec 9; noodles mean Food; the evening means after 6 PM; and the place is Allston.
- **Expected card:** Ramen night for grad students · Wed, Dec 9, 6:00 PM · Allston

### 3. Friday night skate at the Frog Pond

```text
My study group meets every evening this week except the night before Saturday. On my free night, is there anything I could do outside near Beacon Hill?
```

- **The model works out:** the night before Saturday is Friday, Dec 11, and "outside" means Outdoors near Beacon Hill.
- **Expected card:** Friday night skate at the Frog Pond · Fri, Dec 11, 7:00 PM · Beacon Hill

### 4. Winter choral concert

```text
My paper is due in five days and I'll need a break that evening. My roommate loves singing in choirs, so is there anything musical we could go to?
```

- **The model works out:** five days after Monday is Saturday, Dec 12, and choirs mean Music.
- **Expected card:** Winter choral concert · Sat, Dec 12, 7:30 PM · Back Bay

### 5. Sunday afternoon pottery open house

```text
I want to try something with clay this weekend, but Saturday I'm busy all day. Anything in Charlestown?
```

- **The model works out:** the weekend without Saturday is Sunday, Dec 13, and clay means Arts.
- **Expected card:** Sunday afternoon pottery open house · Sun, Dec 13, 1:00 PM · Charlestown

## Backup questions

These also returned only the expected event in every check.

| Question | Expected card |
| --- | --- |
| `Exactly one week from today I'll finally be done with my thesis draft. I'd like to spend that morning working quietly next to other people in the South End. Anything?` | Quiet co-working and study session · Mon, Dec 14 |
| `I get paid ten days from today and want to treat my roommates to dinner in Chinatown that evening. Any food events?` | Dumplings and board games · Thu, Dec 17 |
| `My last final is eleven days from today. Where can I celebrate the end of the semester with friends near Fenway that evening?` | End-of-semester send-off · Fri, Dec 18 |

**To compare with the rule-based parser:** `food in Allston on Wednesday` returns the same ramen night without calling the model.

## If something goes wrong

- **"Could you rephrase that?" on a question from this list.** The model call failed. Wait a minute and send it again.
  - The free Gemini key allows **15 model questions per minute**.
  - Google also sometimes answers "high demand" for a moment.
- **Every question gets "Could you rephrase that?"** This laptop has no model key. Gemini only works on a laptop with `code/AI_Movie_Chatbot/.env` (see PR #52).
- **"No matches."** Check the date. These questions only work on Monday, Dec 7.

## How these were checked

On Monday, Dec 7, each question went through the app's chat code three times, with today set to 8:00, 9:30 and 11:00 PM, using `gemini-3.5-flash-lite`. Every run returned only the expected event. The five main questions were also sent through the running website.

| AI tool | Assistance | Team input |
| --- | --- | --- |
| Claude Code (Claude Opus) | Wrote and ran the candidate questions against the live model, kept those that always returned the expected event, and drafted this list. | Daniel Winnie asked for five problem-solving questions per day in the style of the finals-week example and set up the model key. |
