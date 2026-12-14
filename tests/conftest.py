"""Pytest fixtures for PrepMate automated test suite."""

import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from config import TestConfig
from models import db


@pytest.fixture
def app():
    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    """Register and log in a primary test candidate."""
    res = client.post(
        "/api/register",
        json={
            "full_name": "Ujjwal Choudhary",
            "email": "ujjwal@prepmate.edu",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert res.status_code == 201
    return client
