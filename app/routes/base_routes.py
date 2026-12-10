"""Parent of every routes class.

A child only describes itself, like a model does:
  NAME        the blueprint's name, used in url_for("name.endpoint")   e.g. "exam_api"
  URL_PREFIX  put in front of every URL, or None                       e.g. "/api"
  CONTROLLER  the controller class whose methods answer the URLs       e.g. ExamApiController
and writes register(), adding its URLs with self.add(...). Building the blueprint and the
controller, and wrapping a view in its login or role check, are inherited from here.
"""
from abc import ABC, abstractmethod

from flask import Blueprint

from app.auth import login_required, role_required


class BaseRoutes(ABC):
    NAME = None
    URL_PREFIX = None
    CONTROLLER = None

    def __init__(self):
        if self.NAME is None or self.CONTROLLER is None:
            raise NotImplementedError(f"{type(self).__name__} must set NAME and CONTROLLER")
        # import_name is the child's module, as Flask expects (it was __name__ there before).
        self.bp = Blueprint(self.NAME, type(self).__module__, url_prefix=self.URL_PREFIX)
        self.controller = self.CONTROLLER()

    def add(self, rule, endpoint, view, *, roles=None, login=False, methods=None):
        """Add one URL.
        roles=("teacher", "admin")  only those roles (and logged in): role_required
        login=True                  any logged-in user: login_required
        neither                     public
        """
        if roles:
            view = role_required(*roles)(view)
        elif login:
            view = login_required(view)
        self.bp.add_url_rule(rule, endpoint, view, methods=methods)

    @abstractmethod
    def register(self):
        """Child: add its URLs with self.add(...) and return self.bp."""
