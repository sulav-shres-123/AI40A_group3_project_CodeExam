"""User model: one row of the users table."""
import secrets

from werkzeug.security import check_password_hash, generate_password_hash

from app.models.base_model import BaseModel


class User(BaseModel):
    ROLES = ("student", "teacher", "admin")

    def __init__(self, id, name, email, password_hash, role, active, must_change_password=False):
        self.id = id
        self.name = name
        self.email = email
        self.password_hash = password_hash
        self.role = role
        self.active = bool(active)
        self.must_change_password = bool(must_change_password)

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["name"], row["email"], row["password_hash"], row["role"], row["active"],
                   row.get("must_change_password", 0))

    @classmethod
    def find_by_id(cls, user_id):
        return cls.from_row(cls.db().fetch_one("SELECT * FROM users WHERE id = %s", (user_id,)))

    @classmethod
    def find_by_email(cls, email):
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM users WHERE email = %s", (email.strip().lower(),)))

    @classmethod
    def create(cls, name, email, password, role, active=True):
        if role not in cls.ROLES:
            raise ValueError(f"Unknown role: {role}")
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                "INSERT INTO users (name, email, password_hash, role, active) VALUES (%s, %s, %s, %s, %s)",
                (name.strip(), email.strip().lower(), generate_password_hash(password), role, int(active)))
        return cls.find_by_id(new_id)

    @classmethod
    def create_with_temporary_password(cls, name, email, role):
        """An account made by an admin. Returns (user, temporary_password).

        Only the hash is stored. The plain temporary password exists only in the return value,
        so the admin can be shown it once; the user must set their own at first login (US-11).
        """
        temporary_password = secrets.token_urlsafe(9)
        user = cls.create(name, email, temporary_password, role)
        db = cls.db()
        with db.transaction():
            db.execute("UPDATE users SET must_change_password = 1 WHERE id = %s", (user.id,))
        user.must_change_password = True
        return user, temporary_password

    @classmethod
    def list_all(cls):
        rows = cls.db().fetch_all("SELECT * FROM users ORDER BY role, name, id")
        return [cls.from_row(row) for row in rows]

    def set_role(self, role):
        if role not in self.ROLES:
            raise ValueError(f"Unknown role: {role}")
        db = self.db()
        with db.transaction():
            db.execute("UPDATE users SET role = %s WHERE id = %s", (role, self.id))
        self.role = role

    def to_dict(self):
        """Safe to send to the browser: never includes password_hash."""
        return {"id": self.id, "name": self.name, "email": self.email,
                "role": self.role, "active": self.active}

    def set_active(self, active):
        db = self.db()
        with db.transaction():
            db.execute("UPDATE users SET active = %s WHERE id = %s", (int(active), self.id))
        self.active = bool(active)

    def set_password(self, new_password):
        """The user's own new password: hash it and clear the temporary-password flag."""
        new_hash = generate_password_hash(new_password)
        db = self.db()
        with db.transaction():
            db.execute("UPDATE users SET password_hash = %s, must_change_password = 0 WHERE id = %s",
                       (new_hash, self.id))
        self.password_hash = new_hash
        self.must_change_password = False

    def reset_temporary_password(self):
        """Give the account a new temporary password (admin reset). Returns it once."""
        temporary_password = secrets.token_urlsafe(9)
        new_hash = generate_password_hash(temporary_password)
        db = self.db()
        with db.transaction():
            db.execute("UPDATE users SET password_hash = %s, must_change_password = 1 WHERE id = %s",
                       (new_hash, self.id))
        self.password_hash = new_hash
        self.must_change_password = True
        return temporary_password

    def update_details(self, name=None, email=None):
        """Change the name and/or email. The email is stored trimmed and lower-case."""
        if name is not None:
            self.name = name.strip()
        if email is not None:
            self.email = email.strip().lower()
        db = self.db()
        with db.transaction():
            db.execute("UPDATE users SET name = %s, email = %s WHERE id = %s",
                       (self.name, self.email, self.id))

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
