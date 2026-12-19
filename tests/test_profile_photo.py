"""Profile photos: every logged-in user can upload, replace or remove their own photo."""
import io
import os

import pytest
from PIL import Image

from app.models.user import User
from tests.conftest import ADMIN, STUDENT, TEACHER


def image_bytes(fmt="PNG", size=(40, 40), color=(220, 40, 40)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    return buffer.getvalue()


PNG_BYTES = image_bytes("PNG")
GIF_BYTES = image_bytes("GIF", color=(40, 80, 220))


def upload(client, data=PNG_BYTES, filename="me.png", **extra):
    payload = {"photo": (io.BytesIO(data), filename)}
    payload.update(extra)
    return client.post("/account/photo", data=payload, content_type="multipart/form-data")


def test_profile_photo_page_needs_login(client):
    response = client.get("/account/photo")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.parametrize("person", [ADMIN, TEACHER, STUDENT])
def test_every_role_can_open_the_profile_photo_page(client, login, person):
    login(person)
    page = client.get("/account/photo")
    assert page.status_code == 200
    assert b'enctype="multipart/form-data"' in page.data
    assert b'name="photo"' in page.data
    assert b'href="/account/photo"' in page.data
    assert b'id="cropStage"' in page.data
    assert b"profile_photo.js" in page.data
    # The photo page stays inside the role's dashboard shell.
    assert b'id="dashLayout"' in page.data
    assert b'id="sideNav"' in page.data
    dash_path = {
        ADMIN["email"]: b'/admin/dashboard',
        TEACHER["email"]: b'/teacher/dashboard',
        STUDENT["email"]: b'/student/dashboard',
    }[person["email"]]
    assert b'href="' + dash_path + b'"' in page.data
    assert b"Back to dashboard" in page.data


@pytest.mark.parametrize("person", [ADMIN, TEACHER, STUDENT])
def test_every_role_can_upload_a_profile_photo(client, login, app, user_id, audit_rows, person):
    login(person)
    response = upload(client)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/account/photo")

    uid = user_id(person)
    with app.app_context():
        stored = User.find_by_id(uid)
        assert stored.profile_photo.endswith(".jpg")
        path = os.path.join(app.config["AVATAR_UPLOAD_DIR"], stored.profile_photo)
        assert os.path.isfile(path)

    photo = client.get(f"/avatars/{uid}.svg")
    assert photo.status_code == 200
    assert photo.mimetype == "image/jpeg"
    assert photo.data.startswith(b"\xff\xd8\xff")
    assert photo.headers["Cache-Control"] == "no-cache"

    row = audit_rows()[-1]
    assert row["action"] == "user.profile_photo_updated"
    assert row["actor_id"] == uid
    assert row["target_id"] == uid
    assert row["details"] is None


def test_upload_requires_a_file(client, login, app, user_id):
    login(STUDENT)
    response = client.post("/account/photo", data={}, content_type="multipart/form-data")
    assert response.status_code == 400
    assert b"Choose a photo" in response.data
    assert b'id="dashLayout"' in response.data
    with app.app_context():
        assert User.find_by_id(user_id(STUDENT)).profile_photo is None


@pytest.mark.parametrize("data,filename", [
    (b"not an image", "fake.png"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "x.svg"),
])
def test_upload_rejects_non_image_files(client, login, app, user_id, data, filename):
    login(STUDENT)
    response = upload(client, data=data, filename=filename)
    assert response.status_code == 400
    assert b"Use a valid PNG, JPG, GIF, WebP or BMP image." in response.data
    with app.app_context():
        assert User.find_by_id(user_id(STUDENT)).profile_photo is None


def test_large_photo_is_resized_and_compressed_under_1mb(client, login, app, user_id):
    login(STUDENT)
    buffer = io.BytesIO()
    Image.effect_noise((1600, 1200), 120).convert("RGB").save(buffer, format="PNG")
    big_photo = buffer.getvalue()
    assert len(big_photo) > 1024 * 1024          # bigger than the old hard limit

    response = upload(client, big_photo, "big.png")
    assert response.status_code == 302

    uid = user_id(STUDENT)
    with app.app_context():
        stored = User.find_by_id(uid)
        path = os.path.join(app.config["AVATAR_UPLOAD_DIR"], stored.profile_photo)
        assert os.path.getsize(path) <= 1024 * 1024
        with Image.open(path) as saved:
            assert saved.format == "JPEG"
            assert max(saved.size) <= 1024

    photo = client.get(f"/avatars/{uid}.svg")
    assert photo.mimetype == "image/jpeg"
    assert len(photo.data) <= 1024 * 1024


def test_replacing_a_photo_removes_the_old_file(client, login, app, user_id):
    login(STUDENT)
    uid = user_id(STUDENT)
    upload(client, PNG_BYTES, "one.png")
    with app.app_context():
        first = User.find_by_id(uid).profile_photo
    upload(client, GIF_BYTES, "two.gif")
    with app.app_context():
        second = User.find_by_id(uid).profile_photo

    assert first != second
    assert not os.path.exists(os.path.join(app.config["AVATAR_UPLOAD_DIR"], first))
    assert os.path.isfile(os.path.join(app.config["AVATAR_UPLOAD_DIR"], second))

    photo = client.get(f"/avatars/{uid}.svg")
    assert photo.mimetype == "image/jpeg"
    assert photo.data.startswith(b"\xff\xd8\xff")


def test_removing_a_photo_restores_the_generated_avatar(client, login, app, user_id, audit_rows):
    login(STUDENT)
    uid = user_id(STUDENT)
    upload(client)
    with app.app_context():
        old = User.find_by_id(uid).profile_photo

    response = client.post("/account/photo", data={"action": "remove"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/account/photo")

    with app.app_context():
        assert User.find_by_id(uid).profile_photo is None
    assert not os.path.exists(os.path.join(app.config["AVATAR_UPLOAD_DIR"], old))
    assert audit_rows()[-1]["action"] == "user.profile_photo_removed"

    photo = client.get(f"/avatars/{uid}.svg")
    assert photo.status_code == 200
    assert photo.mimetype == "image/svg+xml"
    assert photo.data.startswith(b"<svg")
