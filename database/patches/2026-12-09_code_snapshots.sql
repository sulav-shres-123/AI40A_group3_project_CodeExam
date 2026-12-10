-- US-16: append-only code snapshots for auto-save.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-09_code_snapshots.sql
CREATE TABLE IF NOT EXISTS code_snapshots (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  INT NOT NULL,
    question_id INT NOT NULL,
    code        MEDIUMTEXT NOT NULL,
    saved_at    DATETIME NOT NULL,
    CONSTRAINT fk_cs_session FOREIGN KEY (session_id) REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT fk_cs_question FOREIGN KEY (question_id) REFERENCES questions (id) ON DELETE CASCADE,
    INDEX idx_cs_lookup (session_id, question_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
