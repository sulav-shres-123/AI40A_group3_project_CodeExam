-- US-17: append-only workspace integrity signals (tab blur, fullscreen exit, paste attempt,
-- reconnect). occurred_at comes from the server clock, never the browser.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-18_integrity_events.sql
CREATE TABLE IF NOT EXISTS integrity_events (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  INT NOT NULL,
    event_type  VARCHAR(30) NOT NULL,
    occurred_at DATETIME NOT NULL,
    detail      VARCHAR(255) NULL,
    CONSTRAINT fk_integrity_events_session FOREIGN KEY (session_id)
        REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT ck_integrity_events_type
        CHECK (event_type IN ('tab_blur', 'fullscreen_exit', 'paste_attempt', 'reconnect')),
    KEY idx_integrity_events_session_time (session_id, occurred_at),
    KEY idx_integrity_events_session_id (session_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
