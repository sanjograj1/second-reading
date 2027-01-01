# Design decisions

**Compare answers, not wording.** A model can be asked whether a question is unclear, but nearly every business question is. Whether the answer changes can be checked by running it.

**Each unclear word becomes a table in the query.** The model writes the query once and swaps the meaning underneath. The alternative, a full query for each meaning, lets the queries drift apart in other ways, and then the numbers differ for the wrong reason.

**Ask one thing at a time.** With two unclear words, one choice sometimes settles both. The word to ask about first is the one that changes the answer most often when everything else stays the same.

**Trusted numbers guard saved meanings.** A saved meaning affects everyone's later answers, so it has to agree with what finance and the board already use. If the trusted number itself is wrong, someone should change it on purpose.

**A meaning that fails is still usable once.** Blocking it would push people back to spreadsheets.

**SQLite decides what is safe.** The database's own authorizer refuses anything except reading. Checking the SQL text for forbidden words is easy to get around.

**Meanings are rechecked every time.** Two meanings that agree in March can differ in June, so "it doesn't matter" is never saved.
