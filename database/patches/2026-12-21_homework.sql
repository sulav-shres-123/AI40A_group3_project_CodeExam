-- US-31/US-32: homework assignments, their questions, draft snapshots and late attempts.
-- Apply once to an existing database; schema.sql contains the same definitions.

CREATE TABLE IF NOT EXISTS homework_assignments (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    class_id   INT NOT NULL,
    title      VARCHAR(255) NOT NULL,
    due_at     DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_hw_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_hw_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT,
    KEY idx_hw_class (class_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS homework_questions (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    homework_id INT NOT NULL,
    question_id INT NOT NULL,
    position    INT NOT NULL,
    CONSTRAINT uq_hw_question UNIQUE (homework_id, question_id),
    CONSTRAINT fk_hq_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_hq_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS homework_snapshots (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    homework_id INT NOT NULL,
    student_id  INT NOT NULL,
    question_id INT NOT NULL,
    code        MEDIUMTEXT NOT NULL,
    saved_at    DATETIME NOT NULL,
    KEY idx_hs_lookup (homework_id, student_id, question_id, id),
    CONSTRAINT fk_hs_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_hs_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_hs_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

ALTER TABLE practice_attempts
    ADD COLUMN homework_id INT NULL,
    ADD COLUMN is_late TINYINT(1) NOT NULL DEFAULT 0,
    ADD KEY idx_practice_attempts_homework (homework_id, student_id, question_id),
    ADD CONSTRAINT fk_practice_attempts_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE;
