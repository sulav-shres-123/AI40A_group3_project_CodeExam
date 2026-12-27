-- Accounts (US-01, US-11, US-29, changed 1 Dec): an account made by an admin gets a temporary
-- password, and the user must set their own before using the app.
-- Run once on your local codeexam database, e.g.:
--   mysql -u codeexam -p codeexam < database/patches/2026-12-02_must_change_password.sql

ALTER TABLE users ADD COLUMN must_change_password TINYINT(1) NOT NULL DEFAULT 0 AFTER active;
