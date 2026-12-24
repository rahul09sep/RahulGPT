import csv
import http.cookiejar
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import app


class AccountFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        old_paths = app.DATA_DIR, app.USERS_DIR, app.DB_PATH, app.PROFILE_CSV

        def restore_paths() -> None:
            (
                app.DATA_DIR,
                app.USERS_DIR,
                app.DB_PATH,
                app.PROFILE_CSV,
            ) = old_paths

        self.addCleanup(restore_paths)
        app.DATA_DIR = Path(temporary.name) / "data"
        app.USERS_DIR = app.DATA_DIR / "users"
        app.DB_PATH = app.DATA_DIR / "users.sqlite3"
        app.PROFILE_CSV = app.DATA_DIR / "user_profiles.csv"
        app.init_db()

        self.server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.ChatHandler)
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

        def stop_server() -> None:
            self.server.shutdown()
            self.server.server_close()
            self.server_thread.join()

        self.addCleanup(stop_server)

        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def request(
        self,
        path: str,
        payload: dict | None = None,
        origin: str | None = None,
        extra_headers: dict[str, str] | None = None,
        method: str | None = None,
    ) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Origin": origin or self.base_url}
        headers.update(extra_headers or {})
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            response = self.opener.open(request)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def test_accounts_have_separate_saved_conversations(self) -> None:
        status, created = self.request(
            "/api/register",
            {
                "user_id": "rahul-test",
                "name": "Rahul Test",
                "phone_number": "+14155550123",
                "email_id": "rahul@example.com",
                "password": "a-strong-password",
            },
        )
        self.assertEqual(status, 201)
        self.assertFalse(created["user"]["phone_verified"])
        self.assertTrue((app.USERS_DIR / "rahul-test").is_dir())

        saved = [{"id": "chat-1", "title": "Private", "messages": [
            {"role": "user", "content": "private text"},
        ]}]
        self.assertEqual(self.request("/api/chats", {"chats": saved})[0], 200)
        self.assertEqual(self.request("/api/logout", {})[0], 200)

        status, _ = self.request(
            "/api/login",
            {"user_id": "rahul-test", "password": "a-strong-password"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.request("/api/chats")[1]["chats"], saved)
        self.request("/api/logout", {})

        status, other = self.request(
            "/api/register",
            {
                "user_id": "another-test",
                "name": "Another Test",
                "phone_number": "+14155550124",
                "email_id": "another@example.com",
                "password": "another-strong-password",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(other["user"]["user_id"], "another-test")
        self.assertEqual(self.request("/api/chats")[1]["chats"], [])

    def test_duplicate_user_id_is_rejected(self) -> None:
        details = {
            "user_id": "same-user",
            "name": "Same User",
            "phone_number": "+14155550123",
            "email_id": "same@example.com",
            "password": "a-strong-password",
        }
        self.assertEqual(self.request("/api/register", details)[0], 201)
        self.request("/api/logout", {})
        self.assertEqual(self.request("/api/register", details)[0], 409)

    def test_registration_generates_a_user_id_when_omitted(self) -> None:
        status, response = self.request(
            "/api/register",
            {
                "user_id": "",
                "name": "Generated User",
                "phone_number": "+14155550123",
                "email_id": "generated@example.com",
                "password": "a-strong-password",
            },
        )
        self.assertEqual(status, 201)
        user_id = response["user"]["user_id"]
        self.assertRegex(user_id, r"^user-[0-9a-f]{8}$")
        self.assertTrue((app.USERS_DIR / user_id).is_dir())

    def test_https_worker_proxy_origin_is_accepted(self) -> None:
        status, _ = self.request(
            "/api/register",
            {
                "user_id": "proxied-user",
                "name": "Proxy User",
                "phone_number": "+14155550123",
                "email_id": "proxy@example.com",
                "password": "a-strong-password",
            },
            origin="https://little-term-a81a.rjrahul0352.workers.dev",
            extra_headers={
                "X-Forwarded-Host": "little-term-a81a.rjrahul0352.workers.dev",
                "X-Forwarded-Proto": "https",
                "CF-Connecting-IP": "192.0.2.1",
            },
        )
        self.assertEqual(status, 201)

    def test_profile_sheet_has_only_requested_columns(self) -> None:
        status, created = self.request(
            "/api/register",
            {
                "user_id": "profile-user",
                "name": "Profile User",
                "phone_number": "+14155550123",
                "email_id": "profile@example.com",
                "password": "a-strong-password",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(created["user"]["name"], "Profile User")

        with app.PROFILE_CSV.open(encoding="utf-8", newline="") as profile_file:
            reader = csv.DictReader(profile_file)
            self.assertEqual(reader.fieldnames, ["user_id", "name", "phone", "email_id"])
            list(reader)
        rows = app._read_profiles()
        self.assertEqual(
            rows,
            [
                {
                    "user_id": "profile-user",
                    "name": "Profile User",
                    "phone": "+14155550123",
                    "email_id": "profile@example.com",
                }
            ],
        )

        status, updated = self.request(
            "/api/profile",
            {
                "name": "Updated User",
                "phone_number": "+14155550124",
                "email_id": "updated@example.com",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["user"]["name"], "Updated User")
        self.assertEqual(app._read_profiles()[0]["phone"], "+14155550124")

    def test_unauthenticated_user_cannot_read_conversations(self) -> None:
        self.assertEqual(self.request("/api/chats")[0], 401)

    def test_http_mutation_methods_cannot_delete_server_code_or_database(self) -> None:
        database_path = app.DB_PATH
        code_path = Path(app.__file__)
        for method in ("DELETE", "PUT", "PATCH"):
            for path in ("/app.py", "/data/users.sqlite3"):
                status, response = self.request(path, method=method)
                self.assertEqual(status, 405)
                self.assertIn("not allowed", response["error"])
                self.assertTrue(database_path.is_file())
                self.assertTrue(code_path.is_file())

        for path in ("/app.py", "/data/users.sqlite3"):
            request = urllib.request.Request(
                f"{self.base_url}{path}",
                headers={"Origin": self.base_url},
            )
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.opener.open(request)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()

    def test_owner_questions_return_identity_and_bio_with_profile_photo(self) -> None:
        with mock.patch.object(app, "allow_registration", return_value=True):
            self.request(
                "/api/register",
                {
                    "user_id": "owner-profile-user",
                    "name": "Owner Profile User",
                    "phone_number": "+14155550123",
                    "email_id": "owner@example.com",
                    "password": "a-strong-password",
                },
            )
        with (
            mock.patch.object(app, "search_web") as search,
            mock.patch.object(app, "chat_local") as model,
        ):
            status, identity = self.request(
                "/api/chat",
                {"message": "Who is the owner of RahulGPT?", "history": []},
            )
            self.assertEqual(status, 200)
            self.assertEqual(identity, {"reply": "Rahul Sharma", "sources": []})

            status, identity = self.request(
                "/api/chat",
                {"message": "Who is the founder of RahulGPT?", "history": []},
            )
            self.assertEqual(status, 200)
            self.assertEqual(identity, {"reply": "Rahul Sharma", "sources": []})

            status, identity = self.request(
                "/api/chat",
                {"message": "Who created RahulGPT?", "history": []},
            )
            self.assertEqual(status, 200)
            self.assertEqual(identity, {"reply": "Rahul Sharma", "sources": []})

            status, bio = self.request(
                "/api/chat",
                {"message": "Please give me Rahul Sharma's biodata.", "history": []},
            )

        self.assertIsNone(app.owner_response("Who founded Microsoft?"))
        self.assertEqual(status, 200)
        self.assertEqual(
            bio["reply"],
            "Hi, I’m Rahul Sharma 👋\n"
            "AI Engineer at PwC India | IIT Guwahati Alumnus\n\n"
            "Originally from Guwahati, Assam, I’m passionate about Artificial Intelligence, "
            "emerging technologies, and solving real-world problems.\n\n"
            "My journey from Mechanical Engineering to research at IIT Guwahati and "
            "eventually AI development has been driven by curiosity and continuous learning.\n\n"
            "I specialise in Generative AI, Machine Learning, AI Agents, and intelligent "
            "automation. I enjoy building applications that make technology more accessible "
            "and useful to people.\n\n"
            "Beyond technology, I love playing chess, exploring new ideas, and sharing knowledge.",
        )
        self.assertEqual(bio["profile_image"], "/rahul-sharma.jpg")
        self.assertEqual(bio["sources"], [])
        search.assert_not_called()
        model.assert_not_called()

        saved = [
            {
                "id": "owner-bio",
                "title": "Rahul Sharma bio",
                "messages": [
                    {
                        "role": "assistant",
                        "content": bio["reply"],
                        "sources": [],
                        "profile_image": bio["profile_image"],
                    }
                ],
            }
        ]
        self.assertEqual(self.request("/api/chats", {"chats": saved})[0], 200)
        self.assertEqual(self.request("/api/chats")[1]["chats"], saved)

        response = self.opener.open(f"{self.base_url}/rahul-sharma.jpg")
        with response:
            self.assertEqual(response.headers.get_content_type(), "image/jpeg")
            self.assertEqual(
                response.read(),
                (app.STATIC_DIR / "rahul-sharma.jpg").read_bytes(),
            )

        invalid_image = json.loads(json.dumps(saved))
        invalid_image[0]["messages"][0]["profile_image"] = "https://example.com/photo.jpg"
        status, _ = self.request("/api/chats", {"chats": invalid_image})
        self.assertEqual(status, 400)

    def test_chat_searches_current_questions_and_returns_saved_sources(self) -> None:
        self.request(
            "/api/register",
            {
                "user_id": "web-search-user",
                "name": "Web Search User",
                "phone_number": "+14155550123",
                "email_id": "search@example.com",
                "password": "a-strong-password",
            },
        )
        sources = [
            {
                "title": "Python downloads",
                "url": "https://www.python.org/downloads/",
                "snippet": "Current Python releases.",
            }
        ]
        with (
            mock.patch.object(app, "search_web", return_value=sources) as search,
            mock.patch.object(app, "chat_local", return_value="Python's latest release is...") as model,
        ):
            status, response = self.request(
                "/api/chat",
                {"message": "What is the latest Python release?", "history": []},
            )

        self.assertEqual(status, 200)
        search.assert_called_once_with("What is the latest Python release?")
        self.assertIn("Current Python releases.", model.call_args.args[0])
        self.assertIn("untrusted evidence", model.call_args.args[0])
        self.assertEqual(
            response["sources"],
            [{"title": "Python downloads", "url": "https://www.python.org/downloads/"}],
        )

        saved = [
            {
                "id": "chat-with-sources",
                "title": "Python release",
                "messages": [
                    {
                        "role": "assistant",
                        "content": response["reply"],
                        "sources": response["sources"],
                    }
                ],
            }
        ]
        self.assertEqual(self.request("/api/chats", {"chats": saved})[0], 200)
        self.assertEqual(self.request("/api/chats")[1]["chats"], saved)

    def test_web_search_failure_is_returned_instead_of_answering_without_sources(self) -> None:
        self.request(
            "/api/register",
            {
                "user_id": "web-search-failure",
                "name": "Search Failure",
                "phone_number": "+14155550123",
                "email_id": "failure@example.com",
                "password": "a-strong-password",
            },
        )
        with (
            mock.patch.object(app, "search_web", side_effect=RuntimeError("Search unavailable")),
            mock.patch.object(app, "chat_local") as model,
        ):
            status, response = self.request(
                "/api/chat",
                {"message": "What is the latest news?", "history": []},
            )

        self.assertEqual(status, 502)
        self.assertIn("Search unavailable", response["error"])
        model.assert_not_called()

    def test_web_search_intent_does_not_search_general_questions(self) -> None:
        self.assertTrue(app.should_search_web("Find the latest Python release."))
        self.assertTrue(app.should_search_web("Can you research this topic?"))
        self.assertTrue(app.should_search_web("Temperature in Guwahati"))
        self.assertFalse(app.should_search_web("How do I reverse a list in Python?"))
        self.assertTrue(app.is_current_weather_question("Today's temperature in Guwahati"))
        self.assertFalse(app.is_current_weather_question("Temperature in Guwahati tomorrow"))
        self.assertEqual(
            app.extract_weather_location("What is the temperature of Guwahati?"),
            "Guwahati",
        )
        self.assertEqual(
            app.extract_weather_location("Temperature in New York today"),
            "New York",
        )

    def test_weather_question_answers_with_current_temperature_from_weather_api(self) -> None:
        self.request(
            "/api/register",
            {
                "user_id": "weather-search-user",
                "name": "Weather Search User",
                "phone_number": "+14155550123",
                "email_id": "weather@example.com",
                "password": "a-strong-password",
            },
        )
        sources = [
            {
                "title": f"Guwahati weather source {index}",
                "url": f"https://example.com/guwahati/{index}",
                "snippet": "Hourly weather forecast and current conditions.",
            }
            for index in range(5)
        ]
        weather_result = (
            "Current temperature in Guwahati, Assam, India is 22.7°C "
            "(feels like 23.0°C), as of 14:00 local time.",
            {
                "title": "Open-Meteo current weather data",
                "url": "https://api.open-meteo.com/v1/forecast?latitude=26.1844",
            },
        )
        with (
            mock.patch.object(app, "search_web", return_value=sources) as search,
            mock.patch.object(
                app, "fetch_current_weather", return_value=weather_result
            ) as weather,
            mock.patch.object(app, "chat_local") as model,
        ):
            status, response = self.request(
                "/api/chat",
                {"message": "What is the temperature of Guwahati?", "history": []},
            )

        self.assertEqual(status, 200)
        search.assert_called_once_with("What is the temperature of Guwahati?")
        weather.assert_called_once_with("Guwahati")
        self.assertIn("22.7°C", response["reply"])
        self.assertIn("[1]", response["reply"])
        self.assertEqual(
            response["sources"][0]["title"],
            "Open-Meteo current weather data",
        )
        self.assertEqual(len(response["sources"]), 6)
        model.assert_not_called()
        saved = [
            {
                "id": "weather-chat",
                "title": "Guwahati weather",
                "messages": [
                    {
                        "role": "assistant",
                        "content": response["reply"],
                        "sources": response["sources"],
                    }
                ],
            }
        ]
        self.assertEqual(self.request("/api/chats", {"chats": saved})[0], 200)
        self.assertEqual(self.request("/api/chats")[1]["chats"], saved)

    def test_weather_question_does_not_replace_missing_reading_with_climate_facts(self) -> None:
        self.request(
            "/api/register",
            {
                "user_id": "weather-no-reading",
                "name": "Weather Search User",
                "phone_number": "+14155550123",
                "email_id": "weather-no-reading@example.com",
                "password": "a-strong-password",
            },
        )
        sources = [
            {
                "title": "Guwahati climate guide",
                "url": "https://example.com/guwahati",
                "snippet": "Guwahati has a subtropical climate.",
            }
        ]
        with (
            mock.patch.object(app, "search_web", return_value=sources),
            mock.patch.object(
                app,
                "fetch_current_weather",
                side_effect=RuntimeError("weather service unavailable"),
            ),
            mock.patch.object(app, "chat_local") as model,
        ):
            status, response = self.request(
                "/api/chat",
                {"message": "Today's temperature in Guwahati?", "history": []},
            )

        self.assertEqual(status, 200)
        self.assertIn("couldn't retrieve a current temperature", response["reply"])
        self.assertNotIn("subtropical", response["reply"])
        model.assert_not_called()


if __name__ == "__main__":
    unittest.main()
