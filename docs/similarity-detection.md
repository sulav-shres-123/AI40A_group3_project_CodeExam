# Similarity detection

Finds answers to the same question that are unusually alike, so a teacher can read them side by side (US-26).

**It is advice, not a verdict.** A high score never changes a grade, tells a student or blocks anyone. Short
problems and textbook solutions can be similar for honest reasons, so a teacher always decides.

Everything runs on our own server with Python's standard library. No code is sent anywhere.

## How it works

```mermaid
flowchart LR
    A["Final answers<br/>to one question"] --> B["Break into tokens,<br/>rename variables"]
    B --> C["Remove the<br/>starter code"]
    C --> D["Cut into groups<br/>of 5 tokens"]
    D --> E["Compare<br/>every pair"]
    E --> F["Flag pairs<br/>at 0.75 or more"]
    F --> G["Teacher decides"]
```

1. **Choose the answers.** Each student's final answer, from finished sessions only. At least two are needed.
2. **Simplify the code.** Comments and layout are dropped, variables become `ID1`, `ID2`, and numbers and text become
   `NUM` and `STR`. Renaming variables therefore doesn't hide a copy:

   ```python
   total = price * 2        # ID1 = ID2 * NUM
   answer = cost * 5        # ID1 = ID2 * NUM
   ```

3. **Remove the starter code,** because everyone has it.
4. **Compare.** Each answer becomes a set of overlapping 5-token groups. For each pair we calculate two values and
   use the higher one:

   | Value | Formula | Finds |
   |---|---|---|
   | Jaccard | shared ÷ all groups in both | Answers that are alike as a whole |
   | Containment | shared ÷ groups in the shorter one | A copy with extra code added |

5. **Keep the pairs worth reading.** Pairs scoring at least 0.25, pairs that share an unusual comment or text, and each
   student's closest match, up to 20 for each question.
6. **Flag** pairs scoring 0.75 or more.

Comparing groups of tokens is a common approach to finding copied programs. The best-known example, MOSS, is
described by [Schleimer, Wilkerson and Aiken (2003)](https://doi.org/10.1145/872757.872770). We compare every group
instead of selecting some of them as MOSS does, because a class is small.

## Using it

It is **off by default**. A teacher turns it on for an exam from the results page, then chooses which questions to compare.
Each flagged pair opens with both answers, what they share, and a choice of **Dismiss** or **Follow up** with a note.

If no answer has changed, the stored results and decisions are reused. If one has, that question is compared
again. Every action is written to the audit log.

## Who can see it

The exam's teacher and admins. Students can't open these pages and aren't told about a flag.

## What it can and can't find

| Finds | Misses | May flag wrongly |
|---|---|---|
| Exact copies | A full rewrite | Very short answers |
| Renamed variables, changed numbers | A different algorithm with the same result | Common textbook solutions |
| Changed comments and layout | Heavily reordered code | |

## Settings

| `.env` | Default | Meaning |
|---|---|---|
| `SIMILARITY_SHINGLE_SIZE` | 5 | Tokens in each group |
| `SIMILARITY_MIN_SCORE` | 0.25 | Lowest score kept |
| `SIMILARITY_FLAG_THRESHOLD` | 0.75 | Score at which a pair is flagged |
| `SIMILARITY_MAX_CANDIDATES` | 20 | Most pairs kept for each question |

## The code

| File | Job |
|---|---|
| `app/services/similarity.py` | Simplifying, comparing and choosing pairs |
| `app/models/similarity_pair.py` | Stored pairs and decisions |
| `app/controllers/teacher_controller.py` | The pages, switches and review form |
| `tests/test_similarity_*.py` | Tests of the calculation, storage and access |
