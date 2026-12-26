-- Persistent first-login acknowledgement of the public privacy notice.
-- Run once on an existing CodeExam database.

ALTER TABLE users
  ADD COLUMN privacy_acknowledged_at DATETIME NULL AFTER profile_photo,
  ADD COLUMN privacy_notice_version VARCHAR(20) NULL AFTER privacy_acknowledged_at;
