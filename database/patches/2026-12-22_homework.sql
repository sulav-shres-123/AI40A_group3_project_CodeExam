-- US-58/59: homework assignments, their questions, saved drafts and late-aware attempts.

CREATE TABLE homework_assignments (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    class_id   INT NOT NULL,
    title      VARCHAR(255) NOT NULL,
    due_at     DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_homework_assignments_class (class_id, due_at),
    CONSTRAINT fk_homework_assignments_teacher FOREIGN KEY (teacher_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_homework_assignments_class FOREIGN KEY (class_id)
        REFERENCES classes (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE homework_questions (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    homework_id INT NOT NULL,
    question_id INT NOT NULL,
    position    INT NOT NULL,
    CONSTRAINT uq_homework_questions UNIQUE (homework_id, question_id),
    CONSTRAINT fk_homework_questions_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_homework_questions_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE homework_drafts (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    homework_id INT NOT NULL,
    student_id  INT NOT NULL,
    question_id INT NOT NULL,
    code        MEDIUMTEXT NOT NULL,
    saved_at    DATETIME NOT NULL,
    CONSTRAINT uq_homework_drafts UNIQUE (homework_id, student_id, question_id),
    KEY idx_homework_drafts_student (student_id, homework_id),
    CONSTRAINT fk_homework_drafts_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_homework_drafts_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_homework_drafts_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE homework_attempts (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    homework_id  INT NOT NULL,
    student_id   INT NOT NULL,
    question_id  INT NOT NULL,
    code         MEDIUMTEXT NOT NULL,
    status       VARCHAR(20) NOT NULL,
    tests_passed INT NULL,
    tests_total  INT NULL,
    is_late      TINYINT(1) NOT NULL DEFAULT 0,
    attempted_at DATETIME NOT NULL,
    KEY idx_homework_attempts_student (student_id, homework_id, attempted_at, id),
    CONSTRAINT fk_homework_attempts_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_homework_attempts_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_homework_attempts_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT ck_homework_attempts_status CHECK (status IN ('completed', 'error'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
