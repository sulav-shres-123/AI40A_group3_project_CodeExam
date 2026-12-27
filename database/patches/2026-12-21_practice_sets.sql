-- Practice sets: teacher-authored ordered bundles of practice questions.
-- Apply once to an existing database; schema.sql contains the same definitions.

CREATE TABLE IF NOT EXISTS practice_sets (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    class_id   INT NULL,
    title      VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ps_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_ps_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT,
    KEY idx_ps_teacher (teacher_id),
    KEY idx_ps_class (class_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS practice_set_questions (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    set_id      INT NOT NULL,
    question_id INT NOT NULL,
    position    INT NOT NULL,
    CONSTRAINT uq_psq_question UNIQUE (set_id, question_id),
    CONSTRAINT fk_psq_set FOREIGN KEY (set_id)
        REFERENCES practice_sets (id) ON DELETE CASCADE,
    CONSTRAINT fk_psq_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
