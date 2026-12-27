-- Foundation for US-03, US-08, US-12 and US-13: which classes sit an exam, and one
-- exam session per student per exam. Needs the US-29 patch (classes) first.
-- Run once on your local codeexam database, e.g.:
--   mysql -u codeexam -p codeexam < database/patches/2026-12-01_exam_classes_sessions.sql

CREATE TABLE exam_classes (
    exam_id  INT NOT NULL,
    class_id INT NOT NULL,
    PRIMARY KEY (exam_id, class_id),
    CONSTRAINT fk_ec_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_ec_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- started_at and deadline_at are always set by the server (app/services/clock.py), never the browser.
-- RESTRICT on exam_id is intended: an exam that students have started can't be deleted (US-03).
CREATE TABLE exam_sessions (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    exam_id         INT NOT NULL,
    student_id      INT NOT NULL,
    started_at      DATETIME NOT NULL,
    deadline_at     DATETIME NOT NULL,
    time_multiplier DECIMAL(4, 2) NOT NULL DEFAULT 1.00,
    extra_minutes   INT NOT NULL DEFAULT 0,
    status          VARCHAR(20) NOT NULL DEFAULT 'active',
    submitted_at    DATETIME NULL,
    CONSTRAINT uq_session_per_student UNIQUE (exam_id, student_id),
    CONSTRAINT fk_es_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE RESTRICT,
    CONSTRAINT fk_es_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_es_status CHECK (status IN ('active', 'submitted', 'expired'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
