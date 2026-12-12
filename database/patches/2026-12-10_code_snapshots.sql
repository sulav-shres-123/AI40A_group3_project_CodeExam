-- Saved code during an exam (US-19, 10 Dec): every save is a new row; the newest one per
-- question is what the expiry sweep auto-submits. Run once on your local codeexam database:
--   mysql -u codeexam -p codeexam < database/patches/2026-12-10_code_snapshots.sql

CREATE TABLE code_snapshots (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  INT NOT NULL,
    question_id INT NOT NULL,
    code        MEDIUMTEXT NOT NULL,
    saved_at    DATETIME NOT NULL,
    KEY idx_code_snapshots_lookup (session_id, question_id, id),
    CONSTRAINT fk_snapshots_session FOREIGN KEY (session_id)
        REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT fk_snapshots_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
