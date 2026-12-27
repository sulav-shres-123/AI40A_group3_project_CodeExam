"""App factory: builds the Flask app. The website, the worker and the tests all call create_app()."""
from flask import Flask, g, jsonify, render_template, request
from flask_wtf.csrf import CSRFProtect

import config
from app.auth import (load_current_user, require_password_change,
                      require_privacy_acknowledgement)
from app.database import close_db

csrf = CSRFProtect()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(config)          # copies every UPPERCASE name from config.py
    if test_config:
        app.config.update(test_config)      # tests point at codeexam_test here

    csrf.init_app(app)                      # every POST needs a CSRF token
    app.before_request(load_current_user)   # g.user = who is logged in (or None)
    app.before_request(require_password_change)   # temporary password -> set your own first
    app.before_request(require_privacy_acknowledgement)
    app.teardown_appcontext(close_db)       # always close the DB connection

    from app.services.timefmt import local_time
    app.add_template_filter(local_time)     # {{ when|local_time }}: UTC -> viewer's time

    @app.context_processor
    def inject_current_user():
        # Every template can use {{ current_user }}
        return {"current_user": g.get("user")}

    from app.services.nav_counts import nav_counts

    @app.context_processor
    def inject_nav_counts():
        # The sidebar badges, worked out only when a template asks for them
        return {"nav_counts": lambda: nav_counts(g.get("user"))}

    _register_routes(app)
    _register_error_pages(app)

    # Flask runs after_request functions last-registered first, and the security headers look
    # at the isolation header, so they are registered before it.
    from app.services.security_headers import register_security_headers
    register_security_headers(app)

    from app.services.isolation import register_isolation
    register_isolation(app)                 # US-15: headers for the live console worker
    return app


def _register_routes(app):
    from app.routes.admin_routes import AdminRoutes
    from app.routes.api.admin_api_routes import AdminApiRoutes
    from app.routes.api.ai_hint_api_routes import AiHintApiRoutes
    from app.routes.api.class_api_routes import ClassApiRoutes
    from app.routes.api.discussion_api_routes import DiscussionApiRoutes
    from app.routes.api.exam_api_routes import ExamApiRoutes
    from app.routes.api.homework_api_routes import HomeworkApiRoutes
    from app.routes.api.monitoring_api_routes import MonitoringApiRoutes
    from app.routes.api.practice_api_routes import PracticeApiRoutes
    from app.routes.api.question_api_routes import QuestionApiRoutes
    from app.routes.api.run_api_routes import RunApiRoutes
    from app.routes.api.session_api_routes import SessionApiRoutes
    from app.routes.api.session_question_api_routes import SessionQuestionApiRoutes
    from app.routes.api.session_submission_api_routes import SessionSubmissionApiRoutes
    from app.routes.api.student_exam_api_routes import StudentExamApiRoutes
    from app.routes.api.submissions_api_routes import SubmissionsApiRoutes
    from app.routes.api.test_case_api_routes import TestCaseApiRoutes
    from app.routes.auth_routes import AuthRoutes
    from app.routes.main_routes import MainRoutes
    from app.routes.student_routes import StudentRoutes
    from app.routes.teacher_routes import TeacherRoutes

    # Add one line per routes class as stories are built.
    for routes in (AuthRoutes(), MainRoutes(), TeacherRoutes(), StudentRoutes(), AdminRoutes(),
                   ExamApiRoutes(), QuestionApiRoutes(), TestCaseApiRoutes(),
                   AdminApiRoutes(), ClassApiRoutes(), DiscussionApiRoutes(), RunApiRoutes(),
                   PracticeApiRoutes(),
                   HomeworkApiRoutes(), AiHintApiRoutes(),
                   StudentExamApiRoutes(), SessionQuestionApiRoutes(),
                   SessionSubmissionApiRoutes(), SessionApiRoutes(),
                   MonitoringApiRoutes(), SubmissionsApiRoutes()):
        app.register_blueprint(routes.register())


def _register_error_pages(app):
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template("errors/500.html"), 500

    @app.errorhandler(413)
    def request_entity_too_large(error):
        if request.path == "/account/photo" and g.get("user") is not None:
            from app.controllers.auth_controller import render_profile_photo_page
            return render_profile_photo_page(
                g.user, "That photo is too large. Choose an image under 32 MB."), 413
        # MAX_CONTENT_LENGTH refused the upload; answer in JSON, not an HTML page.
        return jsonify(error="too_large", message="Upload a file smaller than 1 MB."), 413
