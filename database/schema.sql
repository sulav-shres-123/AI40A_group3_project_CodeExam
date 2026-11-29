-- CodeExam schema. Every table is created here.
-- Load into an EMPTY database (see SKELETON_SETUP.md). Later changes go in database/patches/.
-- The rest of the tables are added by the stories that need them, once the team has
-- chosen between the README section 10 schema and the proposal's ERD.

CREATE TABLE users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(120) NOT NULL,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('student', 'teacher', 'admin') NOT NULL,
    active        TINYINT(1) NOT NULL DEFAULT 1,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE exams (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    title            VARCHAR(255) NOT NULL,
    teacher_id       INT NOT NULL,
    duration_minutes INT NOT NULL,
    opens_at         DATETIME NULL,
    closes_at        DATETIME NULL,
    language         VARCHAR(50) NOT NULL,
    status           VARCHAR(20) NOT NULL,
    CONSTRAINT fk_exams_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_exams_status CHECK (status IN ('draft', 'published', 'closed', 'archived'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
