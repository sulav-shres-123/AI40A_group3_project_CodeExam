"""User model: one row of the users table.

Finding, listing, saving and deleting are inherited from BaseModel; this class only
describes the table and adds the account rules (roles, passwords).
"""
import secrets

from werkzeug.security import check_password_hash, generate_password_hash

from app.models.base_model import BaseModel


class User(BaseModel):
    TABLE = "users"
    COLUMNS = ("id", "name", "email", "password_hash", "role", "active",
               "must_change_password", "profile_photo", "privacy_acknowledged_at",
               "privacy_notice_version")
    DEFAULT_ORDER = "role, name, id"          # list_all() is inherited and uses this
    ROLES = ("student", "teacher", "admin")

    def __init__(self, id, name, email, password_hash, role, active,
                 must_change_password=False, profile_photo=None,
                 privacy_acknowledged_at=None, privacy_notice_version=None):
        self.id = id
        self.name = name
        self.email = email
        self.password_hash = password_hash
        self.role = role
        self.active = bool(active)
        self.must_change_password = bool(must_change_password)
        self.profile_photo = profile_photo
        self.privacy_acknowledged_at = privacy_acknowledged_at
        self.privacy_notice_version = privacy_notice_version

    # from_row, find_by_id, list_all, delete: inherited from BaseModel

    @classmethod
    def find_by_email(cls, email):
        return cls.find_one_where(email=email.strip().lower())

    @classmethod
    def create(cls, name, email, password, role, active=True):
        if role not in cls.ROLES:
            raise ValueError(f"Unknown role: {role}")
        return cls.insert(name=name.strip(), email=email.strip().lower(),
                          password_hash=generate_password_hash(password),
                          role=role, active=int(active))

    @classmethod
    def create_with_temporary_password(cls, name, email, role):
        """An account made by an admin. Returns (user, temporary_password).

        Only the hash is stored. The plain temporary password exists only in the return value,
        so the admin can be shown it once; the user must set their own at first login (US-11).
        """
        temporary_password = secrets.token_urlsafe(9)
        user = cls.create(name, email, temporary_password, role)
        user.save(must_change_password=1)
        return user, temporary_password

    def set_role(self, role):
        if role not in self.ROLES:
            raise ValueError(f"Unknown role: {role}")
        self.save(role=role)

    def set_active(self, active):
        self.save(active=int(active))

    def set_password(self, new_password):
        """The user's own new password: hash it and clear the temporary-password flag."""
        self.save(password_hash=generate_password_hash(new_password), must_change_password=0)

    def acknowledge_privacy(self, version):
        """Persist the notice version. The database supplies the acknowledgement time."""
        from app.database import get_db
        get_db().execute(
            "UPDATE users SET privacy_acknowledged_at = NOW(), "
            "privacy_notice_version = %s WHERE id = %s",
            (version, self.id))
        self.privacy_acknowledged_at = True
        self.privacy_notice_version = version

    def reset_temporary_password(self):
        """Give the account a new temporary password (admin reset). Returns it once."""
        temporary_password = secrets.token_urlsafe(9)
        self.save(password_hash=generate_password_hash(temporary_password),
                  must_change_password=1)
        return temporary_password

    def update_details(self, name=None, email=None):
        """Change the name and/or email. The email is stored trimmed and lower-case."""
        self.save(name=name.strip() if name is not None else self.name,
                  email=email.strip().lower() if email is not None else self.email)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        """Safe to send to the browser: never includes password_hash."""
        return {"id": self.id, "name": self.name, "email": self.email,
                "role": self.role, "active": self.active}
