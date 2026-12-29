# 0003. The commands were written before the program, and one half stays unseen

Date: 2026-12-29

**Situation.** Whoever writes both the program and its test can make the test pass without making the program good.

**Choice.** The commands and their right outcomes were committed before any code. Code deals them into two halves. Phrases and prompt are improved by looking at `tune` only; the numbers in the README come from `report`.

**Rejected.** Letting the model write the commands: it would be judged by what it finds natural.

**Cost.** Both halves come from the same author, so real sentences of the household will score lower. When a failure in `report` is studied and fixed, that half is used up and new commands are needed.
