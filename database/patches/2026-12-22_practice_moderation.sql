-- US-60/61: student-authored practice questions stay pending until a teacher moderates them.
-- Apply once:  mysql -u codeexam -p codeexam_dev < database/patches/2026-12-22_practice_moderation.sql
ALTER TABLE questions
    ADD COLUMN moderation_status VARCHAR(20) NOT NULL DEFAULT 'approved' AFTER approved_at,
    ADD COLUMN rejection_reason VARCHAR(500) NULL AFTER moderation_status,
    ADD CONSTRAINT ck_questions_moderation
        CHECK (moderation_status IN ('pending', 'approved', 'rejected'));
