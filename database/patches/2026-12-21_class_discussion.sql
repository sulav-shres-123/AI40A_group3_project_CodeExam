-- US-34: class discussion board posts.
-- Apply once: mysql -u codeexam_app -p codeexam < database/patches/2026-12-21_class_discussion.sql
CREATE TABLE IF NOT EXISTS discussion_posts (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    class_id    INT NOT NULL,
    author_id   INT NOT NULL,
    question_id INT NULL,
    body        TEXT NOT NULL,
    created_at  DATETIME NOT NULL,
    KEY idx_dp_class_created (class_id, created_at, id),
    CONSTRAINT fk_dp_class FOREIGN KEY (class_id)
        REFERENCES classes (id) ON DELETE CASCADE,
    CONSTRAINT fk_dp_author FOREIGN KEY (author_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_dp_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
