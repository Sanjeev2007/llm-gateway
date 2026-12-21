# Test cases
One command runs every test. Re-run ALL after every batch.

Copy this for each batch:

```
## Batch N: <name>
My ideas:  (word for word, learning batches + risky AI-mode)
Test list: (test name → what it expects)
```

---

## Batch 3: Tables and locked keys (tasks 8–9)
My ideas: none sent
Test list:
- test_second_app_with_taken_name_is_refused → refused (Done when)
- test_key_for_app_that_does_not_exist_is_refused → refused (Done when)
- test_second_working_key_for_same_app_is_refused → refused (pick 3a)
- test_new_working_key_allowed_after_old_one_is_cancelled → allowed
- test_new_app_and_key_start_not_deleted_and_not_cancelled → both start "no"
- test_companies_are_filled_from_settings_on_startup → anthropic, northwind, openai, all up
- test_restart_does_not_duplicate_companies_or_reset_outage_switch → still 3 rows, openai stays down
- test_new_key_starts_with_gw_and_is_different_each_time → gw_ prefix, never repeats (pick 4a)
- test_locked_key_unlocks_to_the_same_key_and_does_not_contain_it → locked text hides the key, unlock gives it back
- test_key_locked_with_one_secret_cannot_be_unlocked_with_another → refused
- test_missing_secret_stops_with_clear_error → error names GATEWAY_KEY_SECRET
- test_bad_secret_stops_with_clear_error → "not a valid secret"
- test_seed_adds_app_and_key_and_printed_key_is_not_in_database → rows exist, printed key nowhere in tables (Done when)
- test_seed_run_twice_is_refused_and_leaves_one_app → refused, 1 app, 1 key
- test_seed_without_secret_adds_nothing → nothing added

## Batch 36: Key search (task 55)
My ideas:
Test list:
- Required: a "viewer is refused" test (my rule, 20 Dec). This batch is AI-only, so I check the test names for 2 minutes.

## Bug triggers
One line per bug: `<bug name>: trigger → expected after fix`

