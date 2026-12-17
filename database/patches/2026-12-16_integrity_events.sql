-- US-27: integrity signals logged during an exam for the live monitoring dashboard.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-16_integrity_events.sql
CREATE TABLE IF NOT EXISTS integrity_events (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  INT NOT NULL,
    event_type  VARCHAR(30) NOT NULL,
    occurred_at DATETIME NOT NULL,
    detail      VARCHAR(255) NULL,
    KEY idx_ie_session_type (session_id, event_type),
    CONSTRAINT fk_ie_session FOREIGN KEY (session_id)
        REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT ck_ie_event_type
        CHECK (event_type IN ('tab_blur', 'fullscreen_exit', 'paste_attempt', 'reconnect'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
