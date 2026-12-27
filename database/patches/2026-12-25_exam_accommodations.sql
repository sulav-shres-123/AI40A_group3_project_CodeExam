-- Extra time set for a student before they start an exam (US-09).
-- Starting the app adds this automatically (database/local_setup.py). By hand:
--   mysql -u codeexam -p codeexam_dev < database/patches/2026-12-25_exam_accommodations.sql
CREATE TABLE IF NOT EXISTS exam_accommodations (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    exam_id         INT NOT NULL,
    student_id      INT NOT NULL,
    time_multiplier DECIMAL(4, 2) NOT NULL DEFAULT 1.00,
    extra_minutes   INT NOT NULL DEFAULT 0,
    updated_at      DATETIME NOT NULL,
    CONSTRAINT uq_accommodation UNIQUE (exam_id, student_id),
    CONSTRAINT fk_acc_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_acc_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
