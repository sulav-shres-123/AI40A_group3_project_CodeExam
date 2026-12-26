-- 26 Dec: one index and two foreign keys.
-- Starting the app adds these automatically (database/local_setup.py). By hand, apply once:
--   mysql -u codeexam -p codeexam_dev < database/patches/2026-12-26_sweep_index_and_foreign_keys.sql

-- The worker looks for active sessions past their deadline every few seconds; without this
-- index MySQL read the whole table each time.
ALTER TABLE exam_sessions ADD KEY idx_es_sweep (status, deadline_at);

-- Replies whose post is gone can't be shown anywhere; the key needs them removed first.
DELETE reply FROM discussion_posts reply
    LEFT JOIN discussion_posts post ON post.id = reply.parent_id
    WHERE reply.parent_id IS NOT NULL AND post.id IS NULL;
ALTER TABLE discussion_posts
    ADD CONSTRAINT fk_dp_parent FOREIGN KEY (parent_id)
        REFERENCES discussion_posts (id) ON DELETE CASCADE;

-- Hints are kept when their homework is deleted, because they count towards the hint limit.
UPDATE ai_hints hint LEFT JOIN homework_assignments hw ON hw.id = hint.homework_id
    SET hint.homework_id = NULL
    WHERE hint.homework_id IS NOT NULL AND hw.id IS NULL;
ALTER TABLE ai_hints
    ADD KEY idx_ah_homework (homework_id),
    ADD CONSTRAINT fk_ah_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE SET NULL;
