import unittest

from flask import Flask
from app import create_app


class TestRoutes(unittest.TestCase):

    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_app_creation(self):
        self.assertIsInstance(self.app, Flask)

    def test_home_page(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "MBA CET Mock Test Tracker",
            response.get_data(as_text=True)
        )

    def test_static_css(self):
        response = self.client.get(
            "/static/css/style.css"
        )
        self.addCleanup(response.close)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/css")

    def test_unknown_route(self):
        response = self.client.get("/invalid-route")

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()