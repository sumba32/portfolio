# Tester program (issue #51)

While Ellesmont is a test version (practice money), every signed-in client is a tester. Ethan owns who gets in and
what we ask them. This is how it works.

## 1. Who gets in: invite codes
Admin → More → Tools → **Sign-ups and invite codes**:
- Set "Who can create an account" to **Invite code only**.
- **Posting it publicly (TikTok)?** Make one code per video, for example "TikTok 1" with 25 uses. Then press **Copy link**
  next to it: the link opens a page that explains the test, with the code already filled in. The uses left tell you which
  video worked. Send the link in a reply or message to each person who comments.
- **When a group is full,** the app offers the waitlist. Make a new code when you want more people.
- **Limits:** the bot looks after 100 practice accounts and pings you at 80. Sign-up emails start at 30 an hour
  (Supabase → Authentication → Rate Limits), so don't let in more than about 25 people an hour.
- Create a code for each person or group. Put who it's for in the note (for example "Mr. Lee's class"), how many
  people can use it, and when it expires.
- Send them the code with the link. Here's a message you can copy:

> Hi! You're invited to test Ellesmont, a long-term investing app we're building. It uses practice money only, so
> nothing real is bought or sold and it can't cost you anything. Sign up at https://sumba32.github.io/portfolio/
> with the invite code **XXXX-XXXX**. Once you're in, tap **Send feedback** any time. We read every message.

## 2. The welcome, the questions and the monthly note: `beta.json`
All the words testers see live in `beta.json` at the top of the repo. Change them there (a normal pull request) and
the app picks them up; no code changes.

- **`welcome`**: the card on a tester's Home until they tap "Got it". `title`, `body`, and `try` (a short list of
  things to try).
- **`questions`**: the feedback form, in order. Each one has an `id`, a `label` and a `type`:
  - `scale`: a 1–5 rating (`low` and `high` are the words under 1 and 5)
  - `choice`: pick one of `options`
  - `text`: a box to write in
  - `yes`: a checkbox (for example, "You can contact me about this")

  Keep an `id` the same once people have answered it, or older answers lose their question. Use a new `id` for a new question.
- **`notes`**: the monthly "what we changed because of you" note. Add one at the top each month:
  ```json
  {"month": "2027-01", "title": "What we changed in January because of you", "items": ["The plan screen explains what \"points\" means", "Sign-up tells you why a password is too weak"]}
  ```
  Testers see the newest note as a card on Home (until they tap "Got it"). The Feedback page shows every note.
  **Only list real changes that actually shipped.**

## 3. Reading feedback
Admin → More → Tools → **Tester feedback** shows:
- **where testers are**: how many signed up, finished the questions, and so on. A big drop between two steps is the part to fix
- every message, newest first, with the tester's name
- how many messages came in this month, and the average "how easy" rating
- **Download CSV**, to sort the messages or share them at the Monday meeting
- **Log as a complaint**: if a message is really a complaint, log it so it's kept with the other complaint records
  (Oversight → Complaints)

## 4. The monthly routine (first week of each month)
1. Read last month's feedback in Admin (or the CSV).
2. Turn the good ideas into GitHub issues.
3. After changes ship, add that month's note to `beta.json` listing what changed because of testers.

## Privacy
Feedback is saved in the tester's own account data, so only they and Ellesmont staff can see it. The form asks
people not to include passwords or account numbers. Feedback isn't emailed anywhere and isn't public.
