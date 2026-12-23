-- Teacher instructions and the tab-switch warning count for each exam.
-- Starting the app adds these automatically (database/local_setup.py). By hand:
--   mysql -u codeexam -p codeexam_dev < database/patches/2026-12-23_exam_instructions.sql
ALTER TABLE exams
    ADD COLUMN instructions TEXT NULL AFTER status,
    ADD COLUMN tab_warning_after INT NOT NULL DEFAULT 3 AFTER instructions;
