# Handling a personal data request

What an administrator does when someone asks to see, correct, export or delete their data.

**Status:** a proposed procedure. The College must approve it, including the time limits, which follow the UK GDPR.

## Steps

1. **Record it.** Note the date, the person, what they ask for and who is dealing with it.
2. **Check who they are,** using the College's usual way of verifying students and staff.
3. **Find their data.** The tables are listed in the [data inventory](data-inventory.md). Everything is linked to their
   row in `users`, directly or through `exam_sessions`.
4. **Act on it,** using the table below.
5. **Reply within one month.** A complex request can take two more, if the person is told why.

| Request | What to do |
|---|---|
| **See or export** | Copy their rows to CSV or JSON. Leave out the password hash. There is no export button yet, so someone with database access does this |
| **Correct** | Change a name or email on the **Users** page. The change is added to the audit log |
| **Delete** | Turn off the account first. Then delete or anonymise what the College doesn't have to keep |
| **Object** | Consider objections to similarity checking or integrity events case by case. A teacher can turn similarity checking off for an exam |

## Before replying

- Remove other people's data. A similarity record involves **two** students, so never show one the other's code or name.
- Don't reveal hidden tests that are still in use.
- If something can't be deleted because it is an academic record, say so and give the reason.
