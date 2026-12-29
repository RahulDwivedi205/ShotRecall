# Manual pilot (milestone 01)

Test the search idea before training a model (from the brief).

1. Ask five teammates to find three comparable attempts from a previous practice. Time their normal method (phone gallery / Drive).
2. For a different example, prepare the five closest matches by hand and let them pick again. Alternate which method each person tries first.
3. Ask which comparisons changed what they would practise next.
4. Invite them to send a fresh session within seven days. A compliment doesn't count as a repeat visit.

**Decision rule.** If fewer than three of five players return with new footage, interview them before adding features.

## Running it in the app

Open **Pilot** in the web app. Add each teammate. The page tells you which method they start with (the order alternates) and gives each method a stopwatch: stop it when the player has three comparable clips. Tick *Changed what they'd practise* when it did, and record whether they returned within 7 days. The summary shows both medians, the speed-up and the decision rule.

## Measuring time in the app

The web app records `search_opened` (with a timestamp) and `comparison_opened` events in `usage_events`.
Time to three clips = the time from a `search_opened` to the third `comparison_opened` for the same query. A new search restarts the clock. `/pilot` reports the median. The SQL below does the same by hand on Postgres.

```sql
with s as (select user_id, payload->>'query' q, min(created_at) t0 from usage_events where kind='search_opened' group by 1,2),
c as (select user_id, payload->>'query' q, created_at, row_number() over (partition by user_id, payload->>'query' order by created_at) n
      from usage_events where kind='comparison_opened')
select percentile_cont(0.5) within group (order by extract(epoch from c.created_at - s.t0)) as median_seconds
from s join c using (user_id, q) where c.n = 3;
```

## Filming checklist

* Same side-on view, whole batter in frame, phone at hip height.
* One stroke per clip: four drives, four pulls, four defensive shots per session. Keep the mishits.
* Adults who have given consent only.
