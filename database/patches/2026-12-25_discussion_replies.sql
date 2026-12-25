-- #46 (25 Dec): replies to a discussion post (one level) and a mark when a post was edited.
-- A reply's parent_id is the post it answers; deleting a post deletes its replies in the app.
-- Apply once:  mysql -u codeexam -p codeexam_dev < database/patches/2026-12-25_discussion_replies.sql
ALTER TABLE discussion_posts
    ADD COLUMN parent_id INT NULL AFTER question_id,
    ADD COLUMN edited_at DATETIME NULL AFTER created_at,
    ADD KEY idx_dp_parent (parent_id);
