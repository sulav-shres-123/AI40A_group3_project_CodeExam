"""The "error" label of a JSON refusal says what kind of refusal it is (#47, #67)."""
from app.controllers.api.helpers import error


def test_error_labels_follow_the_status(app):
    with app.test_request_context():
        assert error("Bad input.")[0].get_json()["error"] == "validation"
        assert error("No.", status=403)[0].get_json()["error"] == "forbidden"
        assert error("Missing.", status=404)[0].get_json()["error"] == "not_found"
        response, status = error("This exam session has ended.", status=409)
        assert status == 409
        assert response.get_json() == {"error": "conflict",
                                       "message": "This exam session has ended."}
