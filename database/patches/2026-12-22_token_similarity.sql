-- Local token-based code similarity: exam/question toggles and pair rows.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-22_token_similarity.sql
ALTER TABLE exams
    ADD COLUMN similarity_enabled TINYINT(1) NOT NULL DEFAULT 0 AFTER status;

ALTER TABLE questions
    ADD COLUMN similarity_enabled TINYINT(1) NOT NULL DEFAULT 0 AFTER approved_at;

CREATE TABLE IF NOT EXISTS similarity_pairs (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    exam_id         INT NOT NULL,
    question_id     INT NOT NULL,
    submission_a_id INT NOT NULL,
    submission_b_id INT NOT NULL,
    local_score     DECIMAL(5, 4) NOT NULL,
    shared_features JSON NOT NULL,
    flagged         TINYINT(1) NOT NULL DEFAULT 0,
    snapshot_hash   CHAR(64) NOT NULL,
    review_decision VARCHAR(20) NULL,
    reviewed_by     INT NULL,
    reviewed_at     DATETIME NULL,
    review_note     TEXT NULL,
    created_at      DATETIME NOT NULL,
    UNIQUE KEY uq_similarity_pair (question_id, submission_a_id, submission_b_id),
    KEY idx_similarity_pairs_exam_question (exam_id, question_id),
    KEY idx_similarity_pairs_flagged (exam_id, question_id, flagged),
    KEY idx_similarity_pairs_question_snapshot (question_id, snapshot_hash),
    CONSTRAINT fk_similarity_pairs_exam FOREIGN KEY (exam_id)
        REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_a FOREIGN KEY (submission_a_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_b FOREIGN KEY (submission_b_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_reviewer FOREIGN KEY (reviewed_by)
        REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT ck_similarity_pairs_order CHECK (submission_a_id < submission_b_id),
    CONSTRAINT ck_similarity_pairs_local_score CHECK (local_score >= 0 AND local_score <= 1),
    CONSTRAINT ck_similarity_pairs_flagged CHECK (flagged IN (0, 1)),
    CONSTRAINT ck_similarity_pairs_review
        CHECK (review_decision IS NULL OR review_decision IN ('dismissed', 'follow_up'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
