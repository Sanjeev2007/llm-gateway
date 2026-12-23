# Task notes
One line per batch. Full block only when something happened
(wrong prediction, rejection, bug, quiz gap).

Copy these:

```
Batch N (tasks a–b) · learning|ai|ai-screen · model: <name-effort> · read: full|test-list|click · bugs: none|<names>

## Batch N: <name>   (only when something happened)
Predicted:
Happened:
I was wrong about:
Rejected:
Can I explain it?:
```

---


## Batch 3: Tables and locked keys
Predicted:
Task 8: "I guess this completely works on the Postgres SQL part of thing. So it creates the necessary tables that we have planned earlier, and then it'll populate the tables with the necessary attributes again which you have decided earlier, and then create the keys for the required attributes. So all this is done when we this is done, and everything is verified once we try to create a company with the name that already exists, and if it refuses, then our keys and everything is set correctly."
(Clarified after: "For task 8, I did main apps. Also, keys in the sense I meant the database keys there. And yes, I did design the schema and columns and everything. So that was a typo.")
Task 9: "this key is again encrypted and isn't stored as plain text"
Task 9, the row after the seed: "ID is basically key ID must basically what I probably will use to search, right? Because since every key is assigned a key ID, also the key attribute is the complete key. App is when which app uses this current key, so it's a reference attribute. Cancelled means whether it indicates whether this key is cancelled or not. This is my prediction."
Happened:
I was wrong about:
Rejected:
Can I explain it?:

## From batch 4 on (new process, 22 Dec: the AI writes all the code, I test by hand and review)
Batch 4 (task 10) · model: opus · bugs: none
Batch 5 (tasks 11, 12, 14) · model: opus · bugs: a broken character in a message crashed the reply (found by a test, fixed)
Batch 6 (task 13) · model: opus · bugs: none
Batch 7 (task 15) · model: opus · bugs: none
Round 0 (fixes F1–F7, clean-ups C1–C7 on PR 2) · model: opus · bugs: none
Round 2, PR 4 (tasks 25–27) · model: 25 and 26 sonnet-high, 27 opus-high · bugs: a crash while saving a failure could print a company's error text, key included, in the server log (found by the agent, fixed) · not done until I've tested with the real keys
