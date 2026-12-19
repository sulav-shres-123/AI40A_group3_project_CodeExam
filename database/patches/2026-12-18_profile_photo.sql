-- Profile photos: a user may upload a custom photo instead of the generated initials avatar.
-- Apply once:  mysql -u codeexam -p codeexam_dev < database/patches/2026-12-18_profile_photo.sql
ALTER TABLE users
    ADD COLUMN profile_photo VARCHAR(255) NULL AFTER must_change_password;
