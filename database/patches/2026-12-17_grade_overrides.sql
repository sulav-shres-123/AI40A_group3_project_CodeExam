-- US-? results table / CSV export: manual teacher overrides kept separate from auto_score.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-17_grade_overrides.sql
CREATE TABLE IF NOT EXISTS grade_overrides (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    submission_id INT NOT NULL,
    teacher_id    INT NOT NULL,
    manual_score  DECIMAL(8, 2) NOT NULL,
    comment       TEXT NULL,
    created_at    DATETIME NOT NULL,
    CONSTRAINT uq_go_submission UNIQUE (submission_id),
    CONSTRAINT fk_go_submission FOREIGN KEY (submission_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_go_teacher FOREIGN KEY (teacher_id)
        REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_go_manual_score CHECK (manual_score >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
