# User guide

How to use CodeExam. Your college admin creates your account and gives you a temporary password. The first
time you sign in, you choose your own.

**Go to:** [Students](#for-students) · [Teachers](#for-teachers) · [Admins](#for-admins) ·
[Questions](#common-questions)

## For students

### Taking an exam

1. Open **My Exams** and choose the exam. Reading the instructions doesn't start the timer.
2. Tick the box and press **Start exam**. The timer starts now, and you have one attempt.
3. Write your answer. **Run** runs your program and lets you type input, like a normal terminal.
   **Run sample tests** checks it against the examples.
4. Move between questions in any order. Your code is saved automatically every few seconds.
5. Press **Submit exam** when you finish. If the time runs out first, your saved code is submitted for you.

**If your browser closes or the internet drops,** sign in again and press **Resume exam**. Your code is there.
The timer keeps running while you are away.

**What your teacher can see:** when you leave the exam tab, leave full screen, try to paste, or reconnect.
There is no camera or screen recording. None of this changes your mark by itself.

### Your result

Open the exam again, or **Submissions & Feedback**. Marks are partial: passing 7 of 10 tests on a 10-point
question gives 7 points. For hidden tests you see only whether each one passed. "Grading" means your
answer is waiting its turn, and not that something is wrong.

### Practice and homework

There is no timer and you can try as often as you like. Homework can be handed in after the due date, but it is marked
late. **Get a hint** gives you a pointer, never the answer. To write one, your code is sent to an outside AI service,
so don't put personal details in it.

## For teachers

### Creating an exam

1. On the dashboard, create an exam with a title, a duration, and open and close times.
2. Add questions. Each one needs a statement, points and tests.
   - **Sample tests** are shown to students.
   - **Hidden tests** decide the mark. Use them for unusual cases, such as an empty list.
3. Choose the classes and publish. The page tells you if something is missing.

Once the first student starts, the questions and tests are locked, so everyone is graded in the same way.

### During an exam

**Live Monitor** shows who has started, how many answers are saved, the time left and any events. It updates every
5 seconds. Use **Switch exam** to change exam. Events are a reason to look more closely, not proof of cheating.

You can give a student extra time before or during the exam. Their countdown adjusts by itself.

### After an exam

- **Results** shows every student's marks. **Export CSV** saves them for a spreadsheet.
- **Grading & Overrides** shows each student's code and test results. You can give a different mark with a
  comment. The automatic mark is kept beside it.
- **Token similarity detection**, on the results page, lists similar answers. It is off until you turn it on.
  Read both answers yourself: short or common solutions are often similar for honest reasons.

### Practice and homework

Create practice questions, group them into sets, and assign homework to a class. The homework page shows who has
tried each question. Questions that students write wait in **Practice moderation** until you approve them.

## For admins

| To | Go to |
|---|---|
| Create a teacher or student, or reset a password | **Users**. The temporary password is shown **once**, so copy it |
| Create a class or move a student | **Classes** |
| Add a whole class at once | **Roster Upload**, with a CSV that has `name` and `email` columns. [sample_roster.csv](../sample_roster.csv) is an example, with some wrong rows on purpose |
| See who changed what | **Audit Log** |

Turning off an account signs that person out at once and keeps their work. In a class list upload, wrong rows are skipped and
listed, and the correct ones are added.

## Common questions

| Problem | Answer |
|---|---|
| "Wrong email or password", several times | After 5 failures you must wait 5 minutes. If you forgot the password, ask an admin |
| I can't see my exam | Your class may not be assigned to it, or it isn't published. Ask your teacher |
| My code works with **Run** but fails when graded | Hidden tests check more cases. Also check that the output matches exactly. Spaces at the end of a line don't matter |
| **Run sample tests** says to wait | You can run tests 10 times a minute |
| An answer shows an error instead of a mark | Our system failed, not your code. It is never counted as 0. Tell your teacher |
| The wrong time is shown | Times use your computer's time zone. The server decides when an exam ends |
