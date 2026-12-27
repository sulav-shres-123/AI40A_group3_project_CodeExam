-- US-30: practice-bank metadata on questions.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-15_practice_question_metadata.sql
ALTER TABLE questions
    ADD COLUMN topic VARCHAR(120) NOT NULL DEFAULT 'General' AFTER title,
    ADD COLUMN difficulty VARCHAR(10) NOT NULL DEFAULT 'Medium' AFTER topic,
    ADD CONSTRAINT ck_questions_difficulty
        CHECK (difficulty IN ('Easy', 'Medium', 'Hard'));
